#!/usr/bin/env python3
"""
Crush Conversation Exporter
Export Crush CLI conversations to Markdown, JSON, or HTML format.
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any


class CrushExporter:
    """Export Crush conversations from SQLite database."""

    def __init__(self, db_path: str = None):
        """Initialize exporter with database path."""
        if db_path is None:
            db_path = str(Path.home() / ".crush" / "crush.db")

        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(f"Crush database not found at {self.db_path}")

        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row

    def get_sessions(self, limit: int = None) -> List[Dict[str, Any]]:
        """Get all sessions, optionally limited."""
        query = """
            SELECT id, title, message_count, prompt_tokens,
                   completion_tokens, cost, created_at, updated_at
            FROM sessions
            ORDER BY created_at DESC
        """
        if limit:
            query += f" LIMIT {limit}"

        cursor = self.conn.execute(query)
        return [dict(row) for row in cursor.fetchall()]

    def get_messages(self, session_id: str) -> List[Dict[str, Any]]:
        """Get all messages for a session."""
        query = """
            SELECT id, role, parts, model, created_at, finished_at, provider
            FROM messages
            WHERE session_id = ?
            ORDER BY created_at ASC
        """
        cursor = self.conn.execute(query, (session_id,))
        return [dict(row) for row in cursor.fetchall()]

    def export_session_to_markdown(self, session: Dict, messages: List[Dict]) -> str:
        """Export session to Markdown format."""
        output = []
        created_at = datetime.fromtimestamp(session['created_at'])
        updated_at = datetime.fromtimestamp(session['updated_at'])

        output.append(f"# {session['title']}\n")
        output.append(f"**Session ID:** `{session['id']}`\n")
        output.append(f"**Created:** {created_at.strftime('%Y-%m-%d %H:%M:%S')}\n")
        output.append(f"**Updated:** {updated_at.strftime('%Y-%m-%d %H:%M:%S')}\n")
        output.append(f"**Messages:** {session['message_count']}\n")

        if session.get('model'):
            output.append(f"**Model:** {session['model']}\n")

        if session.get('cost', 0) > 0:
            output.append(f"**Cost:** ${session['cost']:.4f}\n")

        output.append(f"**Tokens:** {session.get('prompt_tokens', 0)} prompt, {session.get('completion_tokens', 0)} completion\n")
        output.append("\n---\n\n")

        for msg in messages:
            role_emoji = {"user": "👤", "assistant": "🤖", "tool": "🔧", "system": "⚙️"}
            emoji = role_emoji.get(msg['role'], "❓")

            if msg['role'] == 'tool':
                output.append(f"#### {emoji} Tool Use\n")
                output.append(f"**Model:** {msg.get('model', 'N/A')}\n")
            elif msg['role'] == 'system':
                output.append(f"#### {emoji} System Message\n")
            elif msg['role'] == 'assistant':
                output.append(f"#### {emoji} Assistant\n")
                if msg.get('model'):
                    output.append(f"**Model:** {msg['model']}\n")
            else:
                output.append(f"#### {emoji} User\n")

            try:
                parts = json.loads(msg['parts'])
                for part in parts:
                    if part.get('type') == 'text':
                        text = part.get('text', '')
                        output.append(f"\n{text}\n")
                    elif part.get('type') == 'tool_use':
                        output.append(f"\n**Tool:** `{part.get('name', 'unknown')}`\n")
                        if part.get('input'):
                            output.append(f"**Parameters:**\n```json\n{json.dumps(part['input'], indent=2)}\n```\n")
                    elif part.get('type') == 'tool_result':
                        output.append(f"\n**Tool Result:**\n")
                        data = part.get('data', {})
                        if data.get('content'):
                            output.append(f"```\n{data['content']}\n```\n")
                        elif data.get('output'):
                            output.append(f"```\n{data['output']}\n```\n")
                        elif part.get('content'):
                            output.append(f"```\n{part['content']}\n```\n")
                    elif part.get('type') == 'image':
                        output.append(f"\n*[Image: {part.get('source', {}).get('type', 'unknown')}]*\n")
            except json.JSONDecodeError:
                output.append(f"\n{msg['parts']}\n")

            output.append("\n")

        return "".join(output)

    def export_session_to_json(self, session: Dict, messages: List[Dict]) -> str:
        """Export session to JSON format."""
        export_data = {
            "session": {
                "id": session['id'],
                "title": session['title'],
                "message_count": session['message_count'],
                "created_at": datetime.fromtimestamp(session['created_at']).isoformat(),
                "updated_at": datetime.fromtimestamp(session['updated_at']).isoformat(),
                "prompt_tokens": session.get('prompt_tokens', 0),
                "completion_tokens": session.get('completion_tokens', 0),
                "cost": session.get('cost', 0),
            },
            "messages": []
        }

        for msg in messages:
            msg_data = {
                "id": msg['id'],
                "role": msg['role'],
                "model": msg.get('model'),
                "provider": msg.get('provider'),
                "created_at": datetime.fromtimestamp(msg['created_at']).isoformat(),
                "finished_at": datetime.fromtimestamp(msg['finished_at']).isoformat() if msg.get('finished_at') else None,
                "parts": json.loads(msg['parts'])
            }
            export_data["messages"].append(msg_data)

        return json.dumps(export_data, indent=2)

    def export_session_to_html(self, session: Dict, messages: List[Dict]) -> str:
        """Export session to HTML format."""
        created_at = datetime.fromtimestamp(session['created_at'])
        updated_at = datetime.fromtimestamp(session['updated_at'])

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{session['title']} - Crush Conversation</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            max-width: 900px;
            margin: 0 auto;
            padding: 20px;
            line-height: 1.6;
            color: #333;
            background: #f5f5f5;
        }}
        .container {{
            background: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #2c3e50;
            border-bottom: 2px solid #3498db;
            padding-bottom: 10px;
        }}
        .metadata {{
            background: #ecf0f1;
            padding: 15px;
            border-radius: 6px;
            margin: 20px 0;
        }}
        .metadata p {{
            margin: 5px 0;
        }}
        .message {{
            margin: 20px 0;
            padding: 15px;
            border-radius: 6px;
            border-left: 4px solid #ddd;
        }}
        .message.user {{
            background: #e8f4f8;
            border-left-color: #3498db;
        }}
        .message.assistant {{
            background: #fef9e7;
            border-left-color: #f1c40f;
        }}
        .message.tool {{
            background: #e8f8f5;
            border-left-color: #2ecc71;
        }}
        .message.system {{
            background: #f4e8f8;
            border-left-color: #9b59b6;
        }}
        .message-header {{
            font-weight: bold;
            margin-bottom: 10px;
            color: #2c3e50;
        }}
        pre {{
            background: #2c3e50;
            color: #ecf0f1;
            padding: 15px;
            border-radius: 4px;
            overflow-x: auto;
        }}
        code {{
            background: #ecf0f1;
            padding: 2px 6px;
            border-radius: 3px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{session['title']}</h1>
        <div class="metadata">
            <p><strong>Session ID:</strong> <code>{session['id']}</code></p>
            <p><strong>Created:</strong> {created_at.strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p><strong>Updated:</strong> {updated_at.strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p><strong>Messages:</strong> {session['message_count']}</p>
            <p><strong>Tokens:</strong> {session.get('prompt_tokens', 0)} prompt, {session.get('completion_tokens', 0)} completion</p>
        </div>
"""

        for msg in messages:
            try:
                parts = json.loads(msg['parts'])
                message_content = ""

                for part in parts:
                    if part.get('type') == 'text':
                        message_content += f"<p>{part.get('text', '')}</p>"
                    elif part.get('type') == 'tool_use':
                        message_content += f"<p><strong>Tool:</strong> <code>{part.get('name', 'unknown')}</code></p>"
                        if part.get('input'):
                            message_content += f"<pre>{json.dumps(part['input'], indent=2)}</pre>"
                    elif part.get('type') == 'tool_result':
                        message_content += f"<p><strong>Tool Result:</strong></p>"
                        data = part.get('data', {})
                        if data.get('content'):
                            message_content += f"<pre>{data['content']}</pre>"
                        elif data.get('output'):
                            message_content += f"<pre>{data['output']}</pre>"
                        elif part.get('content'):
                            message_content += f"<pre>{part['content']}</pre>"
                    elif part.get('type') == 'image':
                        message_content += "<p><em>[Image]</em></p>"

                html += f"""
        <div class="message {msg['role']}">
            <div class="message-header">{msg['role'].title()}</div>
            {message_content}
        </div>
"""
            except json.JSONDecodeError:
                html += f"""
        <div class="message {msg['role']}">
            <div class="message-header">{msg['role'].title()}</div>
            <p>{msg['parts']}</p>
        </div>
"""

        html += """
    </div>
</body>
</html>
"""
        return html

    def export_session(self, session_id: str, output_dir: Path, format: str = "markdown"):
        """Export a single session to file."""
        sessions = self.get_sessions()
        session = next((s for s in sessions if s['id'] == session_id), None)

        if not session:
            raise ValueError(f"Session {session_id} not found")

        messages = self.get_messages(session_id)

        timestamp = datetime.fromtimestamp(session['created_at']).strftime('%Y%m%d')
        safe_title = "".join(c for c in session['title'] if c.isalnum() or c in (' ', '-', '_')).strip()

        if format == "markdown":
            content = self.export_session_to_markdown(session, messages)
            ext = "md"
        elif format == "json":
            content = self.export_session_to_json(session, messages)
            ext = "json"
        elif format == "html":
            content = self.export_session_to_html(session, messages)
            ext = "html"
        else:
            raise ValueError(f"Unsupported format: {format}")

        filename = f"crush-{timestamp}-{safe_title[:50]}-{session_id[:8]}.{ext}"
        output_path = output_dir / filename

        output_path.write_text(content, encoding='utf-8')
        return output_path

    def close(self):
        """Close database connection."""
        self.conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="Export Crush CLI conversations to Markdown, JSON, or HTML",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # List all sessions
  crush-export --list

  # Export a specific session
  crush-export --extract <session-id>

  # Export recent 5 sessions
  crush-export --recent 5

  # Export all sessions
  crush-export --all

  # Export as JSON
  crush-export --format json --all
        """
    )

    parser.add_argument("--list", action="store_true", help="List all sessions")
    parser.add_argument("--extract", type=str, metavar="SESSION_ID", help="Export specific session")
    parser.add_argument("--recent", type=int, metavar="N", help="Export N most recent sessions")
    parser.add_argument("--all", action="store_true", help="Export all sessions")
    parser.add_argument("--format", choices=["markdown", "json", "html"], default="markdown", help="Output format")
    parser.add_argument("--output", type=str, default=".", help="Output directory (default: current)")
    parser.add_argument("--db", type=str, help="Path to crush.db (default: ~/.crush/crush.db)")

    args = parser.parse_args()

    try:
        exporter = CrushExporter(args.db)

        if args.list:
            sessions = exporter.get_sessions()
            print(f"\n{'=' * 80}")
            print(f"Found {len(sessions)} sessions")
            print(f"{'=' * 80}\n")

            for i, session in enumerate(sessions, 1):
                created_at = datetime.fromtimestamp(session['created_at']).strftime('%Y-%m-%d %H:%M')
                print(f"{i:3d}. {session['title'][:50]}")
                print(f"     ID: {session['id']}")
                print(f"     {created_at} | {session['message_count']} msgs | ${session.get('cost', 0):.4f}")
                print()

        elif args.extract:
            output_dir = Path(args.output)
            output_dir.mkdir(parents=True, exist_ok=True)

            output_path = exporter.export_session(args.extract, output_dir, args.format)
            print(f"✓ Exported to {output_path}")

        elif args.recent:
            sessions = exporter.get_sessions(args.recent)
            output_dir = Path(args.output)
            output_dir.mkdir(parents=True, exist_ok=True)

            for session in sessions:
                output_path = exporter.export_session(session['id'], output_dir, args.format)
                print(f"✓ Exported to {output_path.name}")

        elif args.all:
            sessions = exporter.get_sessions()
            output_dir = Path(args.output)
            output_dir.mkdir(parents=True, exist_ok=True)

            for session in sessions:
                output_path = exporter.export_session(session['id'], output_dir, args.format)
                print(f"✓ Exported to {output_path.name}")

        else:
            parser.print_help()

        exporter.close()

    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
