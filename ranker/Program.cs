using System.Text.Json;

var builder = WebApplication.CreateBuilder(args);
builder.Services.ConfigureHttpJsonOptions(options =>
{
    options.SerializerOptions.PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower;
});
var app = builder.Build();
app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
app.MapPost("/rank", (RankRequest request) =>
{
    if (request.Limit is < 1 or > 50 || request.Videos.Count > 1000)
        return (IResult)Results.BadRequest(new { error = "invalid_batch" });
    if (request.Config.Weights.Values.Any(v => !double.IsFinite(v) || v < 0))
        return Results.BadRequest(new { error = "invalid_weights" });
    return Results.Ok(new { items = RankEngine.Rank(request) });
});
app.Run();

