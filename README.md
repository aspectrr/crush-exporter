# Crush Conversation Exporter

Export Crush CLI conversations to Markdown, JSON, or HTML format.

## Features

- **Export Crush conversations** from `~/.crush/crush.db` or custom database paths
- **Filter options**: Export by session ID, recent sessions, or export all
- **Multiple output formats**: Markdown (default), JSON, HTML
- **Clean formatting**: Proper message structure with tool results, user messages, and assistant responses
- **Cross-platform support**: Works on macOS, Linux, and Windows
- **Custom database paths**: Use any `crush.db` file location with `--db` flag

## Installation

```bash
pip install -e .
```

**Note:** If you're experiencing pip issues (e.g., Python 3.14 compatibility), you can run the tool directly without installation:

```bash
PYTHONPATH=. python3 -m crush_exporter.cli [options]
```

## Usage

### Quick Start

```bash
# List all sessions
PYTHONPATH=. python3 -m crush_exporter.cli --list

# Export a specific session
PYTHONPATH=. python3 -m crush_exporter.cli --extract <session-id>

# Export recent 5 sessions
PYTHONPATH=. python3 -m crush_exporter.cli --recent 5

# Export all sessions
PYTHONPATH=. python3 -m crush_exporter.cli --all
```

### Advanced Usage

```bash
# Specify custom output directory
PYTHONPATH=. python3 -m crush_exporter.cli --recent 3 --output ~/crush-backups

# Export as JSON
PYTHONPATH=. python3 -m crush_exporter.cli --format json --all

# Export as HTML
PYTHONPATH=. python3 -m crush_exporter.cli --format html --recent 5

# Use custom database path
PYTHONPATH=. python3 -m crush_exporter.cli --db /path/to/crush.db --list

# Export specific session from custom database
PYTHONPATH=. python3 -m crush_exporter.cli --db /tmp/crush-backup.db --extract <session-id>
```

## Database Structure

The tool reads from Crush's SQLite database (`~/.crush/crush.db`):

- **sessions**: Conversation metadata (title, timestamps, token counts)
- **messages**: Individual messages with role, parts, model info
- **files**: File references per session
- **read_files**: Files read during sessions

## License

MIT License
