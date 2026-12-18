public static class RankEngine
{
    private static double? Cosine(double[]? a, double[]? b)
    {
        if (a is null || b is null || a.Length == 0 || a.Length != b.Length) return null;
        double dot = 0, aa = 0, bb = 0;
        for (int i = 0; i < a.Length; i++)
        {
            dot += a[i] * b[i];
            aa += a[i] * a[i];
            bb += b[i] * b[i];
        }
        var norm = Math.Sqrt(aa * bb);
        return norm > 0 && double.IsFinite(norm) && double.IsFinite(dot)
            ? Math.Clamp(dot / norm, -1, 1) : null;
    }

    private static double? Overlap(Dictionary<string, double>? weights, IEnumerable<string> values)
    {
        if (weights is null || weights.Count == 0) return null;
        double total = weights.Values.Sum();
        return total > 0 ? values.Distinct().Sum(x => weights.GetValueOrDefault(x)) / total : null;
    }

    public static (double Score, Dictionary<string, double?> Parts) Score(
        RankVideo video, ProfileData positive, ProfileData negative, RankConfig config, DateTimeOffset now)
    {
        var f = video.Analysis.Features;
        var sem = Cosine(positive.Semantic, video.Semantic);
        var mood = positive.Mood;
        var vm = f.Mood;
        double? moodScore = mood is { Count: > 0 } && vm is { Count: > 0 }
            ? Math.Clamp(1 - .5 * mood.Keys.Union(vm.Keys)
                .Sum(k => Math.Abs(mood.GetValueOrDefault(k) - vm.GetValueOrDefault(k))), 0, 1) : null;
        var tags = video.Analysis.Tags.Append(video.Category).ToArray();
        var age = Math.Max(0, (now - video.PublishedAt).TotalDays);
        double impressions = video.Stats.GetValueOrDefault("impressions");
        double positives = video.Stats.GetValueOrDefault("positive");
        var parts = new Dictionary<string, double?>
        {
            ["semantic"] = sem.HasValue ? (1 + sem.Value) / 2 : null,
            ["mood"] = moodScore,
            ["genre"] = positive.Genre is { Count: > 0 } && f.Genre is not null
                ? positive.Genre.GetValueOrDefault(f.Genre) : null,
            ["tags"] = Overlap(positive.Tags, tags),
            ["pace"] = positive.Pace.HasValue && f.Pace.HasValue ? 1 - Math.Abs(positive.Pace.Value - f.Pace.Value) : null,
            ["occasion"] = f.Occasion.Count > 0 ? Overlap(positive.Occasion, f.Occasion) : null,
            ["popularity"] = (positives + 1) / (Math.Max(impressions, positives) + 4),
            ["freshness"] = Math.Pow(2, -age / 30)
        };
        double denominator = parts.Where(p => p.Value.HasValue).Sum(p => config.Weights.GetValueOrDefault(p.Key));
        double basis = denominator > 0 ? parts.Where(p => p.Value.HasValue)
            .Sum(p => config.Weights.GetValueOrDefault(p.Key) * p.Value!.Value) / denominator : 0;
        double affinity = Overlap(negative.Tags, tags) ?? 0;
        var ns = Cosine(negative.Semantic, video.Semantic);
        if (ns.HasValue && negative.Count >= 2) affinity = Math.Max(affinity, Math.Max(0, ns.Value));
        double repeat = Math.Min(1, video.Seen / 3.0);
        double final = Math.Clamp(basis - config.NegativePenalty * affinity - config.RepetitionPenalty * repeat, 0, 1);
        parts["base"] = basis;
        parts["negative_affinity"] = affinity;
        parts["repetition_penalty"] = repeat;
        return (final, parts);
    }

    public static List<RankedItem> Rank(RankRequest request)
    {
        var ranked = request.Videos.DistinctBy(v => v.Id)
            .Select(v => (Video: v, Result: Score(v, request.Positive, request.Negative, request.Config, request.Now)))
            .OrderByDescending(x => x.Result.Score).ThenBy(x => x.Video.Id, StringComparer.Ordinal).ToList();
        var first = new List<(RankVideo Video, (double Score, Dictionary<string, double?> Parts) Result)>();
        var deferred = new List<(RankVideo Video, (double Score, Dictionary<string, double?> Parts) Result)>();
        var counts = new Dictionary<string, int>();
        foreach (var item in ranked)
        {
            var service = string.IsNullOrEmpty(item.Video.ServiceId) ? item.Video.Id : item.Video.ServiceId;
            if (counts.GetValueOrDefault(service) >= 2) deferred.Add(item);
            else { first.Add(item); counts[service] = counts.GetValueOrDefault(service) + 1; }
        }
        first.AddRange(deferred);
        int explore = request.Limit >= 5
            ? Math.Clamp((int)Math.Round(request.Limit * request.Config.ExplorationFraction, MidpointRounding.ToEven), 0, request.Limit) : 0;
        var chosen = first.Take(request.Limit - explore).Select(x => (Item: x, Explore: false)).ToList();
        var used = chosen.Select(x => x.Item.Video.Id).ToHashSet();
        chosen.AddRange(first.Where(x => !used.Contains(x.Video.Id)).OrderBy(x => x.Video.Seen)
            .ThenByDescending(x => x.Video.PublishedAt).ThenBy(x => x.Video.Id, StringComparer.Ordinal)
            .Take(explore).Select(x => (Item: x, Explore: true)));
        string[] signals = ["semantic", "mood", "genre", "tags", "pace", "occasion"];
        return chosen.Select(x =>
        {
            var reason = signals.Where(k => x.Item.Result.Parts.GetValueOrDefault(k) >= .7).ToList();
            if (reason.Count == 0) reason.Add("freshness/popularity");
            var v = x.Item.Video;
            return new RankedItem(v.Id, v.Title, v.Category, Math.Round(x.Item.Result.Score, 5),
                x.Item.Result.Parts, reason, x.Explore);
        }).ToList();
    }
}

