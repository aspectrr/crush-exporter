#!/usr/bin/env python3
"""
Crush Conversation Exporter
Export Crush CLI conversations to Markdown, JSON, or HTML format.
"""

import argparse
import html as html_mod
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional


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

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _parse_tool_input(raw_input) -> dict:
        """Parse tool input from string or dict."""
        if raw_input is None:
            return {}
        if isinstance(raw_input, str):
            try:
                return json.loads(raw_input)
            except json.JSONDecodeError:
                return {}
        if isinstance(raw_input, dict):
            return raw_input
        return {}

    @staticmethod
    def _get_text(part: dict) -> str:
        """Extract text from a part, handling Crush's data.text nesting."""
        pdata = part.get('data', {}) or {}
        return pdata.get('text', '') or part.get('text', '')

    def _summarize_tool_call(self, name: str, raw_input) -> str:
        """Return a brief human-readable summary of a tool call."""
        inp = self._parse_tool_input(raw_input)

        if name == 'edit':
            return f"Edited `{inp.get('file_path', '?')}`"
        if name == 'write':
            return f"Wrote `{inp.get('path', inp.get('file_path', '?'))}`"
        if name == 'view':
            return f"Read `{inp.get('file_path', '?')}`"
        if name == 'bash':
            cmd = inp.get('command', '')
            if len(cmd) > 80:
                cmd = cmd[:77] + '...'
            desc = inp.get('description', '')
            return f"Ran `{cmd}`" + (f" — {desc}" if desc else '')
        if name == 'ls':
            return f"Listed `{inp.get('path', '.')}`"
        if name == 'glob':
            return f"Glob `{inp.get('pattern', '*')}` in `{inp.get('path', '.')}`"
        if name in ('sourcegraph', 'search'):
            return f"Searched Sourcegraph: `{inp.get('query', '')}`"
        if name == 'agentic_fetch':
            return f"Fetched `{inp.get('url', '')}`"
        if name == 'crush_info':
            return "Retrieved Crush config"
        if name == 'agent':
            prompt = inp.get('prompt', 'Agent task')
            return prompt[:120] + ('...' if len(prompt) > 120 else '')
        return f"Called `{name}`"

    def _get_subagent_summary(self, parent_session_id: str, call_id: str) -> Optional[dict]:
        """Look up a sub-agent session and return {actions: [...], result: str}."""
        # Sub-agent session IDs are: <some-uuid>$${call_id}
        # The prefix is NOT always the parent session ID, so search by suffix.
        cursor = self.conn.execute(
            "SELECT id FROM sessions WHERE id LIKE ?",
            (f'%$${call_id}',)
        )
        row = cursor.fetchone()
        if not row:
            return None
        subagent_id = dict(row)['id']
        messages = self.get_messages(subagent_id)
        if not messages:
            return None

        actions = []
        final_text = ''

        for msg in messages:
            try:
                parts = json.loads(msg['parts'])
            except json.JSONDecodeError:
                continue

            for part in parts:
                ptype = part.get('type', '')
                pdata = part.get('data', {}) or {}

                if ptype == 'tool_call':
                    name = pdata.get('name', 'unknown')
                    raw_input = pdata.get('input')
                    actions.append(self._summarize_tool_call(name, raw_input))
                elif ptype == 'text' and msg['role'] == 'assistant':
                    text = self._get_text(part)
                    if text:
                        final_text = text

        return {'actions': actions, 'result': final_text}

    def _build_turns(self, messages: List[Dict]) -> List[Dict]:
        """
        Group messages into conversation turns.

        Consecutive assistant + tool messages are merged into a single
        assistant turn so the output reads naturally.
        """
        turns = []
        current = None

        for msg in messages:
            role = msg['role']

            # Tool messages are absorbed — never start a new turn.
            if role == 'tool':
                continue

            if role in ('user', 'system'):
                if current:
                    turns.append(current)
                current = {
                    'role': role,
                    'model': msg.get('model'),
                    'texts': [],
                    'tool_calls': [],
                }
                try:
                    for p in json.loads(msg['parts']):
                        if p.get('type') == 'text':
                            t = self._get_text(p)
                            if t:
                                current['texts'].append(t)
                except json.JSONDecodeError:
                    current['texts'].append(msg['parts'])

            elif role == 'assistant':
                # Merge consecutive assistant messages into one turn.
                if not (current and current['role'] == 'assistant'):
                    if current:
                        turns.append(current)
                    current = {
                        'role': 'assistant',
                        'model': msg.get('model'),
                        'texts': [],
                        'tool_calls': [],
                    }

                if msg.get('model'):
                    current['model'] = msg['model']

                try:
                    for p in json.loads(msg['parts']):
                        ptype = p.get('type', '')
                        if ptype == 'text':
                            t = self._get_text(p)
                            if t:
                                current['texts'].append(t)
                        elif ptype in ('tool_call', 'tool_use'):
                            current['tool_calls'].append(p)
                except json.JSONDecodeError:
                    current['texts'].append(msg['parts'])

        if current:
            turns.append(current)

        return turns

    # ── Markdown ─────────────────────────────────────────────────────────

    def export_session_to_markdown(self, session: Dict, messages: List[Dict]) -> str:
        """Export session to Markdown format with summarized tool calls."""
        out: list = []
        created = datetime.fromtimestamp(session['created_at'])
        updated = datetime.fromtimestamp(session['updated_at'])

        out.append(f"# {session['title']}\n")
        out.append(f"**Session ID:** `{session['id']}`\n")
        out.append(f"**Created:** {created.strftime('%Y-%m-%d %H:%M:%S')}\n")
        out.append(f"**Updated:** {updated.strftime('%Y-%m-%d %H:%M:%S')}\n")
        out.append(f"**Messages:** {session['message_count']}\n")
        if session.get('model'):
            out.append(f"**Model:** {session['model']}\n")
        if session.get('cost', 0) > 0:
            out.append(f"**Cost:** ${session['cost']:.4f}\n")
        out.append(
            f"**Tokens:** {session.get('prompt_tokens', 0)} prompt, "
            f"{session.get('completion_tokens', 0)} completion\n"
        )
        out.append("\n---\n\n")

        session_id = session['id']
        turns = self._build_turns(messages)

        for turn in turns:
            role = turn['role']
            emoji = {'user': '👤', 'assistant': '🤖', 'system': '⚙️'}.get(role, '❓')

            if role == 'assistant':
                out.append(f"#### {emoji} Assistant\n")
                if turn.get('model'):
                    out.append(f"**Model:** {turn['model']}\n")
            elif role == 'system':
                out.append(f"#### {emoji} System\n")
            else:
                out.append(f"#### {emoji} User\n")

            for text in turn['texts']:
                out.append(f"\n{text}\n")

            for part in turn['tool_calls']:
                pdata = part.get('data', {}) or {}
                name = pdata.get('name', part.get('name', 'unknown'))
                raw_input = pdata.get('input', part.get('input'))

                if name == 'agent':
                    call_id = pdata.get('id', '')
                    prompt = self._parse_tool_input(raw_input).get('prompt', 'Agent task')
                    summary = self._get_subagent_summary(session_id, call_id)

                    out.append(
                        f"\n<details>\n"
                        f"<summary>🤖 <strong>Sub-agent:</strong> "
                        f"{html_mod.escape(prompt[:120])}</summary>\n\n"
                    )
                    if summary and summary.get('actions'):
                        out.append("**Actions:**\n")
                        for a in summary['actions']:
                            out.append(f"- {a}\n")
                        out.append("\n")
                    if summary and summary.get('result'):
                        result = summary['result']
                        if len(result) > 600:
                            result = result[:597] + '...'
                        out.append(f"**Result:** {result}\n\n")
                    out.append("</details>\n")
                else:
                    label = self._summarize_tool_call(name, raw_input)
                    out.append(f"\n> 📎 {label}\n")

            out.append("\n---\n\n")

        return "".join(out)

    # ── JSON ─────────────────────────────────────────────────────────────

    def export_session_to_json(self, session: Dict, messages: List[Dict]) -> str:
        """Export session to JSON format (full fidelity)."""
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

    # ── HTML ─────────────────────────────────────────────────────────────

    def export_session_to_html(self, session: Dict, messages: List[Dict]) -> str:
        """Export session to HTML format with summarized tool calls."""
        created = datetime.fromtimestamp(session['created_at'])
        updated = datetime.fromtimestamp(session['updated_at'])

        parts_html = []

        session_id = session['id']
        turns = self._build_turns(messages)

        for turn in turns:
            role = turn['role']
            content_parts = []

            for text in turn['texts']:
                content_parts.append(f"<p>{html_mod.escape(text)}</p>")

            for part in turn['tool_calls']:
                pdata = part.get('data', {}) or {}
                name = pdata.get('name', part.get('name', 'unknown'))
                raw_input = pdata.get('input', part.get('input'))

                if name == 'agent':
                    call_id = pdata.get('id', '')
                    prompt = self._parse_tool_input(raw_input).get('prompt', 'Agent task')
                    summary = self._get_subagent_summary(session_id, call_id)

                    detail = '<details><summary>🤖 <strong>Sub-agent:</strong> '
                    detail += html_mod.escape(prompt[:120])
                    detail += '</summary>'
                    if summary and summary.get('actions'):
                        detail += '<p><strong>Actions:</strong></p><ul>'
                        for a in summary['actions']:
                            detail += f'<li>{html_mod.escape(a)}</li>'
                        detail += '</ul>'
                    if summary and summary.get('result'):
                        result = summary['result']
                        if len(result) > 600:
                            result = result[:597] + '...'
                        detail += f'<p><strong>Result:</strong> {html_mod.escape(result)}</p>'
                    detail += '</details>'
                    content_parts.append(detail)
                else:
                    label = html_mod.escape(self._summarize_tool_call(name, raw_input))
                    content_parts.append(
                        f'<div class="tool-action">📎 {label}</div>'
                    )

            inner = "\n".join(content_parts) if content_parts else ""
            css_class = role
            header = {'user': '👤 User', 'assistant': '🤖 Assistant', 'system': '⚙️ System'}.get(role, role.title())
            model_line = ""
            if role == 'assistant' and turn.get('model'):
                model_line = f'<span class="model-tag">{html_mod.escape(turn["model"])}</span>'

            parts_html.append(
                f'<div class="message {css_class}">\n'
                f'  <div class="message-header">{header} {model_line}</div>\n'
                f'  {inner}\n'
                f'</div>'
            )

        messages_html = "\n".join(parts_html)

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html_mod.escape(session['title'])} - Crush Conversation</title>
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
        .metadata p {{ margin: 5px 0; }}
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
        .message.system {{
            background: #f4e8f8;
            border-left-color: #9b59b6;
        }}
        .message-header {{
            font-weight: bold;
            margin-bottom: 10px;
            color: #2c3e50;
        }}
        .model-tag {{
            font-weight: normal;
            font-size: 0.85em;
            color: #7f8c8d;
            margin-left: 8px;
        }}
        .tool-action {{
            background: #ecf0f1;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 0.9em;
            color: #555;
            margin: 4px 0;
        }}
        details {{
            background: #f0f7ff;
            border: 1px solid #d0e3f7;
            border-radius: 6px;
            padding: 10px;
            margin: 8px 0;
        }}
        details summary {{
            cursor: pointer;
            font-weight: 500;
        }}
        details ul {{
            margin: 8px 0;
            padding-left: 20px;
        }}
        details li {{
            margin: 2px 0;
            font-size: 0.9em;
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
        <h1>{html_mod.escape(session['title'])}</h1>
        <div class="metadata">
            <p><strong>Session ID:</strong> <code>{session['id']}</code></p>
            <p><strong>Created:</strong> {created.strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p><strong>Updated:</strong> {updated.strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p><strong>Messages:</strong> {session['message_count']}</p>
            <p><strong>Tokens:</strong> {session.get('prompt_tokens', 0)} prompt, {session.get('completion_tokens', 0)} completion</p>
        </div>
        {messages_html}
    </div>
</body>
</html>
"""

    # ── Orchestration ────────────────────────────────────────────────────

    def export_session(self, session_id: str, output_dir: Path, format: str = "markdown"):
        """Export a single session to file."""
        sessions = self.get_sessions()
        session = next((s for s in sessions if s['id'] == session_id), None)

        if not session:
            raise ValueError(f"Session {session_id} not found")

        messages = self.get_messages(session_id)

        timestamp = datetime.fromtimestamp(session['created_at']).strftime('%Y%m%d')
        safe_title = "".join(
            c for c in session['title'] if c.isalnum() or c in (' ', '-', '_')
        ).strip()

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
