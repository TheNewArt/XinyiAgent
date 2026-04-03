# XinyiAgent

Enterprise-grade Industrial Agent Framework with LangGraph.

## Quick Start

```bash
# Install dependencies
pip install -e .

# Configure environment
cp .env.example .env
# Edit .env and set your API keys

# Start server
xinyi-agent start --reload

# Or run with uvicorn
uvicorn xinyi_agent.main:app --reload
```

## Documentation

See README.md for complete documentation.

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run linting
black .
ruff check .
mypy src/
```

## License

MIT
