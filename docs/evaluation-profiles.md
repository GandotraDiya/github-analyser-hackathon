# Evaluation profiles

The analyser accepts an optional `evaluation` object on `POST /analyze`. Omit it and the service keeps the V1 behavior: every original metric runs, and `context.provided_context` is required.

The hackathon app owns the checklist UI and stores profiles. This service echoes `profile.id`, `profile.version`, and a hash of the profile on the job result. Do not reuse a stored score when `commit_sha` or that hash changes.

`github_ref` may be a branch name or a 40-character commit SHA. Pull-request URLs are still rejected. An unknown ref fails the job.

Check statuses are `pass`, `fail`, `partial`, `not_verifiable`, and `not_applicable`. A mandatory check that is `not_verifiable` scores 0. An OR group cannot satisfy `mandatory_categories`.

Static analysis does not run the repository. Responsive layout, a live deployment, passing tests, and query cost stay `not_verifiable` unless the source shows the specific pattern. Secret values are redacted.

## AI or agents

```json
{
  "github_url": "https://github.com/owner/repo",
  "evaluation": {
    "id": "ai-hackathon",
    "version": 1,
    "categories": ["ai_integration", "ai_agents"],
    "logic": {
      "op": "or",
      "args": [{"category": "ai_integration"}, {"category": "ai_agents"}]
    }
  }
}
```

## Frontend and backend

```json
{
  "github_url": "https://github.com/owner/repo",
  "evaluation": {
    "id": "fullstack-hackathon",
    "version": 1,
    "categories": ["frontend", "backend"],
    "logic": {
      "op": "and",
      "args": [{"category": "frontend"}, {"category": "backend"}]
    }
  }
}
```

## AI and both stacks

```json
{
  "github_url": "https://github.com/owner/repo",
  "evaluation": {
    "id": "ai-fullstack",
    "version": 1,
    "theme": "Agents for students",
    "problem_statement": "Help students plan study sessions from course materials.",
    "claims": ["Full-stack application", "Two active agents"],
    "categories": ["ai_integration", "ai_agents", "frontend", "backend"],
    "mandatory_categories": ["ai_integration"],
    "logic": {
      "op": "and",
      "args": [
        {"op": "or", "args": [{"category": "ai_integration"}, {"category": "ai_agents"}]},
        {"op": "and", "args": [{"category": "frontend"}, {"category": "backend"}]}
      ]
    }
  }
}
```

## Agents plus testing

```json
{
  "github_url": "https://github.com/owner/repo",
  "evaluation": {
    "id": "agentic-hackathon",
    "version": 1,
    "categories": ["ai_integration", "ai_agents", "testing"],
    "logic": {
      "op": "and",
      "args": [
        {"category": "ai_integration"},
        {"category": "ai_agents"},
        {"category": "testing"}
      ]
    },
    "scoring": {
      "categories": [
        {
          "id": "ai_integration",
          "weight": 30,
          "checks": [
            {"id": "invocation", "mandatory": true, "weight": 10},
            {"id": "output_used", "mandatory": true, "weight": 10},
            {"id": "error_handling", "mandatory": false, "weight": 5}
          ]
        }
      ]
    }
  }
}
```

`GET /categories` lists the ids the checklist can offer. `GET /metrics` is unchanged.
