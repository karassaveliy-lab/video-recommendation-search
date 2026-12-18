public sealed class RankRequest
{
    public List<RankVideo> Videos { get; set; } = [];
    public ProfileData Positive { get; set; } = new();
    public ProfileData Negative { get; set; } = new();
    public RankConfig Config { get; set; } = new();
    public int Limit { get; set; } = 10;
    public DateTimeOffset Now { get; set; } = DateTimeOffset.UtcNow;
}

public sealed class RankConfig
{
    public Dictionary<string, double> Weights { get; set; } = [];
    public double NegativePenalty { get; set; } = .2;
    public double RepetitionPenalty { get; set; } = .15;
    public double ExplorationFraction { get; set; } = .1;
}

public sealed class ProfileData
{
    public double[]? Semantic { get; set; }
    public Dictionary<string, double>? Mood { get; set; }
    public Dictionary<string, double>? Genre { get; set; }
    public Dictionary<string, double>? Tags { get; set; }
    public Dictionary<string, double>? Occasion { get; set; }
    public double? Pace { get; set; }
    public int Count { get; set; }
}

public sealed class VideoAnalysis
{
    public List<string> Tags { get; set; } = [];
    public VideoFeatures Features { get; set; } = new();
}

public sealed class VideoFeatures
{
    public string? Genre { get; set; }
    public Dictionary<string, double>? Mood { get; set; }
    public double? Pace { get; set; }
    public List<string> Occasion { get; set; } = [];
}

public sealed class RankVideo
{
    public string Id { get; set; } = "";
    public string Title { get; set; } = "";
    public string Category { get; set; } = "";
    public string? ServiceId { get; set; }
    public DateTimeOffset PublishedAt { get; set; }
    public VideoAnalysis Analysis { get; set; } = new();
    public double[]? Semantic { get; set; }
    public Dictionary<string, double> Stats { get; set; } = [];
    public int Seen { get; set; }
}

public sealed record RankedItem(
    string VideoId, string Title, string Category, double Score,
    Dictionary<string, double?> ScoreComponents, List<string> Reason, bool Exploration);

