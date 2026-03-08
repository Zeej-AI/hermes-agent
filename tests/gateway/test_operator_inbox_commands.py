from __future__ import annotations

import unittest
from unittest.mock import patch

from gateway.config import Platform
from gateway.platforms.base import MessageEvent
from gateway.session import SessionSource


def _make_event(text: str, *, user_id: str = "12345", chat_id: str = "67890") -> MessageEvent:
    source = SessionSource(
        platform=Platform.TELEGRAM,
        user_id=user_id,
        chat_id=chat_id,
        user_name="testuser",
    )
    return MessageEvent(text=text, source=source)


def _make_runner():
    from gateway.run import GatewayRunner

    runner = object.__new__(GatewayRunner)
    runner.adapters = {}
    return runner


class OperatorInboxCommandTests(unittest.IsolatedAsyncioTestCase):
    def test_format_inbox_update_includes_reroute_commands(self) -> None:
        runner = _make_runner()
        message = runner._format_inbox_update(
            {
                "update_id": "inbox_123",
                "category": "reroute_required",
                "summary": "This task should move to planning.",
                "identifier": "VIJA-123",
                "reply_route": {"kind": "paperclip_reroute"},
            }
        )

        self.assertIn("VIJA-123", message)
        self.assertIn("/route confirm inbox_123", message)
        self.assertIn("/route deny inbox_123", message)

    async def test_handle_route_command_confirms_reroute(self) -> None:
        runner = _make_runner()
        event = _make_event("/route confirm inbox_123 planner")

        with patch("pablo_prime.operator_inbox.confirm_inbox_reroute") as confirm, patch.object(
            runner,
            "_operator_scope_key",
            return_value="telegram:12345",
        ):
            confirm.return_value = {"identifier": "VIJA-123", "target_agent_name": "Planner Hermes"}
            result = await runner._handle_route_command(event)

        confirm.assert_called_once_with("inbox_123", target="planner", scope_key="telegram:12345")
        self.assertIn("Planner Hermes", result)

    async def test_handle_route_command_denies_reroute(self) -> None:
        runner = _make_runner()
        event = _make_event("/route deny inbox_123 not now")

        with patch("pablo_prime.operator_inbox.deny_inbox_reroute") as deny, patch.object(
            runner,
            "_operator_scope_key",
            return_value="telegram:12345",
        ):
            deny.return_value = {"identifier": "VIJA-123"}
            result = await runner._handle_route_command(event)

        deny.assert_called_once_with("inbox_123", note="not now", scope_key="telegram:12345")
        self.assertIn("Denied reroute", result)

    async def test_handle_ops_verify_returns_report_paths(self) -> None:
        runner = _make_runner()
        event = _make_event("/ops verify quick")

        with patch("pablo_prime.operator_runner.run_read_only") as run_read_only:
            run_read_only.return_value = {
                "result": {
                    "success": True,
                    "report_paths": {
                        "summary": "/tmp/signoff.md",
                        "json": "/tmp/signoff.json",
                    },
                }
            }
            result = await runner._handle_ops_command(event)

        run_read_only.assert_called_once()
        self.assertIn("/tmp/signoff.md", result)
        self.assertIn("Verify `quick` finished", result)

    async def test_handle_ops_rollback_previews_destructive_job(self) -> None:
        runner = _make_runner()
        event = _make_event("/ops rollback ckpt_123")

        with patch("pablo_prime.operator_runner.preview_mutation") as preview:
            preview.return_value = {
                "job_id": "job_123",
                "preview": {"summary": "Rollback preview"},
            }
            result = await runner._handle_ops_command(event)

        preview.assert_called_once()
        self.assertIn("job_123", result)
        self.assertIn("CONFIRM DESTRUCTIVE CHANGE", result)

    async def test_handle_ops_openclaw_gateway_status_formats_health(self) -> None:
        runner = _make_runner()
        event = _make_event("/ops openclaw-gateway status")

        with patch("pablo_prime.operator_runner.run_read_only") as run_read_only:
            run_read_only.return_value = {
                "result": {
                    "installed": True,
                    "healthy": True,
                    "port": 18789,
                    "port_listening": True,
                    "launch_agent_path": "/tmp/ai.openclaw.pablo-prime.plist",
                    "service": {"running": True},
                }
            }
            result = await runner._handle_ops_command(event)

        self.assertIn("18789", result)
        self.assertIn("Healthy: `True`", result)

    async def test_handle_ops_browser_status_formats_lane_readiness(self) -> None:
        runner = _make_runner()
        event = _make_event("/ops browser status")

        with patch("pablo_prime.operator_runner.run_read_only") as run_read_only:
            run_read_only.return_value = {
                "result": {
                    "browser_control": {
                        "healthy": True,
                        "port": 18791,
                        "port_listening": True,
                        "url": "http://127.0.0.1:18791/",
                    },
                    "capabilities": {
                        "standard": {"browser": True, "browser_ready": True},
                        "research": {"browser": True, "browser_ready": True},
                    },
                }
            }
            result = await runner._handle_ops_command(event)

        self.assertIn("18791", result)
        self.assertIn("ready `True`", result)

    async def test_handle_ops_signoff_latest_returns_paths(self) -> None:
        runner = _make_runner()
        event = _make_event("/ops signoff latest")

        with patch("pablo_prime.operator_runner.run_read_only") as run_read_only:
            run_read_only.return_value = {
                "result": {
                    "latest_summary_path": "/tmp/signoff-latest.md",
                    "latest_report_path": "/tmp/signoff-latest.json",
                }
            }
            result = await runner._handle_ops_command(event)

        self.assertIn("/tmp/signoff-latest.md", result)
        self.assertIn("/tmp/signoff-latest.json", result)


if __name__ == "__main__":
    unittest.main()
