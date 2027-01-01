"""Automated tests for Claude One Exit (config, upstream generator, scripts)."""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestWslgStartup(unittest.TestCase):
    def test_placeholder_then_real_output(self) -> None:
        repo = mock.MagicMock()
        repo.Gtk.Window = object
        with mock.patch.dict('sys.modules', {'gi': mock.MagicMock(), 'gi.repository': repo}), mock.patch.dict(os.environ):
            app = _load_module('one_exit_app', REPO_ROOT / 'gnome-wslg' / 'one-exit-app.py').better_weston
        with tempfile.TemporaryDirectory() as tmp:
            log = pathlib.Path(tmp) / 'weston.log'
            self.assertFalse(app.wslg_copy_mode(log))
            log.write_bytes(b'[00:00] RDP backend: use_gfxredir = 0\n')
            self.assertTrue(app.wslg_copy_mode(log))
            log.write_bytes(b'[00:00] RDP backend: use_gfxredir = 1\n')
            self.assertFalse(app.wslg_copy_mode(log))
            log.write_bytes(b'Head mode change:rdp-0 NEW width:0, height:0, scale:1\n')

            def publish_output(_delay):
                with log.open('ab') as stream:
                    stream.write(b'Head mode change:rdp-0 NEW width:1920, height:1080, scale:2\n')

            with mock.patch.object(app.time, 'sleep', side_effect=publish_output) as pause:
                app.wait_for_wslg_layout(log, timeout=1)
                pause.assert_called_once()
                app.wait_for_wslg_layout(log)
                app.wait_for_wslg_layout(log.with_suffix('.missing'))
                pause.assert_called_once()


class TestUpstreamGenerator(unittest.TestCase):
    def test_generate_configs_from_synthetic_subscription(self) -> None:
        gen = _load_module("generate_upstream", REPO_ROOT / "upstream-proxy" / "generate-upstream.py")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = pathlib.Path(tmp)
            profile = tmp_dir / "sample-sub.yaml"
            profile.write_text(
                yaml.safe_dump(
                    {
                        "proxies": [
                            {
                                "name": "Private-Blocked",
                                "type": "trojan",
                                "server": "192.168.1.10",
                                "port": 443,
                                "password": "secret",
                            },
                            {
                                "name": "Public-Node-1",
                                "type": "trojan",
                                "server": "node1.invalid",
                                "port": 8443,
                                "password": "demo-password-1",
                            },
                            {
                                "name": "Public-Node-2",
                                "type": "trojan",
                                "server": "node2.invalid",
                                "port": 9443,
                                "password": "demo-password-2",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            fake_map = {"node1.invalid": "1.1.1.1", "node2.invalid": "8.8.8.8"}
            fake_resolver = lambda host: fake_map.get(host, host)
            pool = gen.generate_configs(profile, out_dir=tmp_dir, resolver=fake_resolver)
            self.assertEqual(len(pool), 2)
            self.assertEqual(pool[0]["server"], "1.1.1.1")
            self.assertEqual(pool[1]["server"], "8.8.8.8")

            env_text = (tmp_dir / ".env").read_text(encoding="utf-8")
            self.assertIn("UPSTREAM_IP=1.1.1.1", env_text)
            self.assertIn("UPSTREAM_PORT=8443", env_text)
            self.assertIn("UPSTREAM_ENDPOINTS=1.1.1.1:8443,8.8.8.8:9443", env_text)

            cfg = yaml.safe_load((tmp_dir / "upstream.local.yaml").read_text(encoding="utf-8"))
            self.assertFalse(cfg["dns"]["enable"])
            self.assertIn("MATCH,REJECT", cfg["rules"])
            self.assertFalse(cfg["ipv6"])
            grp = cfg["proxy-groups"][0]
            self.assertEqual(grp["type"], "fallback")
            self.assertEqual(grp["max-failed-times"], 2)

            prov = yaml.safe_load((tmp_dir / "generated-provider.local.yaml").read_text(encoding="utf-8"))
            self.assertEqual(len(prov["proxies"]), 2)
            self.assertEqual(prov["proxies"][0]["name"], "UPLINK_1")
            self.assertEqual(prov["proxies"][1]["name"], "UPLINK_2")
            self.assertFalse(prov["proxies"][0]["udp"])

    def test_multi_protocol_passthrough_and_manual_selection(self) -> None:
        gen = _load_module("generate_upstream_multi", REPO_ROOT / "upstream-proxy" / "generate-upstream.py")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = pathlib.Path(tmp)
            profile = tmp_dir / "multi-sub.yaml"
            profile.write_text(
                yaml.safe_dump(
                    {
                        "proxies": [
                            {
                                "name": "Skipped-Hysteria2",
                                "type": "hysteria2",
                                "server": "hy2.invalid",
                                "port": 443,
                                "password": "pw",
                            },
                            {
                                "name": "Node-SS",
                                "type": "ss",
                                "server": "ss.invalid",
                                "port": 8388,
                                "cipher": "aes-256-gcm",
                                "password": "pw-ss",
                                "dialer-proxy": "should-be-stripped",
                            },
                            {
                                "name": "Node-VLESS",
                                "type": "vless",
                                "server": "vless.invalid",
                                "port": 443,
                                "uuid": "11111111-1111-1111-1111-111111111111",
                                "tls": True,
                                "flow": "xtls-rprx-vision",
                                "reality-opts": {"public-key": "abc", "short-id": "1234"},
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            fake_map = {"hy2.invalid": "9.9.9.9", "ss.invalid": "1.0.0.1", "vless.invalid": "8.8.4.4"}
            pool = gen.generate_configs(
                profile,
                out_dir=tmp_dir,
                resolver=lambda h: fake_map.get(h, h),
                selected_names=["Node-VLESS", "Node-SS"],
            )
            self.assertEqual(len(pool), 2)
            self.assertEqual(pool[0]["_orig_name"], "Node-VLESS")
            self.assertEqual(pool[1]["_orig_name"], "Node-SS")

            prov = yaml.safe_load((tmp_dir / "generated-provider.local.yaml").read_text(encoding="utf-8"))
            p0, p1 = prov["proxies"]
            self.assertEqual(p0["type"], "vless")
            self.assertEqual(p0["servername"], "vless.invalid")
            self.assertEqual(p0["flow"], "xtls-rprx-vision")
            self.assertIn("reality-opts", p0)
            self.assertFalse(p0["udp"])

            self.assertEqual(p1["type"], "ss")
            self.assertEqual(p1["cipher"], "aes-256-gcm")
            self.assertNotIn("dialer-proxy", p1)
            self.assertTrue((tmp_dir / "active-nodes.local.json").is_file())


class TestT3ClaudeBridge(unittest.TestCase):
    def test_resume_id_preserved_and_fork_uses_new_id(self) -> None:
        bridge = _load_module('bridge', REPO_ROOT / 'scripts/t3-claude-bridge.py')
        original, fork = str(bridge.uuid.uuid4()), str(bridge.uuid.uuid4())
        args = ['--resume', original, '--settings', '{"showThinkingSummaries":true}']
        self.assertEqual(bridge.session_id_arg(args), original)
        self.assertEqual(bridge.translate_args(args, REPO_ROOT, 'docker', 'box'), (args, []))
        self.assertEqual(bridge.session_id_arg([*args, '--session-id=' + fork]), fork)
        self.assertIsNone(bridge.session_id_arg(['--resume', '../bad']))
        self.assertIsNone(bridge.session_id_arg(['--resume']))

    def test_session_index_only_exports_verified_identifiers(self) -> None:
        bridge = _load_module('bridge', REPO_ROOT / 'scripts/t3-claude-bridge.py')
        sid, message = str(bridge.uuid.uuid4()), str(bridge.uuid.uuid4())
        row = {'sessionId': sid, 'type': 'user', 'uuid': message}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': tmp}), mock.patch.object(bridge.subprocess, 'run') as run:
            dest = pathlib.Path(tmp) / 'projects' / '-one-exit-t3' / (sid + '.jsonl')
            run.return_value.returncode = 0
            for invalid in ({}, dict(row, sessionId=message), dict(row, type='system')):
                run.return_value.stdout = json.dumps(invalid).encode()
                self.assertFalse(bridge.sync_session_index('docker', 'box', sid))
                self.assertFalse(dest.exists())
            run.return_value.stdout = json.dumps(dict(row, message='private')).encode()
            self.assertTrue(bridge.sync_session_index('docker', 'box', sid))
            self.assertEqual(json.loads(dest.read_text()), row)
            self.assertEqual(run.call_args.kwargs['stdin'], subprocess.DEVNULL)
            run.reset_mock()
            self.assertTrue(bridge.sync_session_index('docker', 'box', sid))
            run.assert_not_called()

    def test_host_to_container_path_mapping(self) -> None:
        bridge = _load_module("t3_claude_bridge", REPO_ROOT / "scripts" / "t3-claude-bridge.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            sub = root / "my-proj" / "src"
            sub.mkdir(parents=True)
            self.assertEqual(bridge.map_host_path_to_container(root, root), "/export")
            self.assertEqual(bridge.map_host_path_to_container(sub, root), "/export/my-proj/src")
            self.assertIsNone(bridge.map_host_path_to_container(root.parent, root))
            # Inline JSON strings (e.g. --settings '{"showThinkingSummaries":true}') must never be treated as paths
            self.assertIsNone(bridge.map_host_path_to_container('{"showThinkingSummaries":true}', root))


class TestDesktopHistory(unittest.TestCase):
    def test_export_only_conversation_text_and_preserve_fork_id(self):
        history = _load_module('history', REPO_ROOT / 'scripts/t3_history.py')
        reader = {'__name__': 'test_reader'}
        exec(history.READER, reader)
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            sid = str(history.uuid.uuid4())
            source = root / (sid + '.jsonl')
            dest = root / 'discovery'
            row = dict(type='user', entrypoint='claude-desktop', sessionId='ancestor', cwd='/export',
                       message={'content': 'question'})
            response = dict(row, type='assistant', message={'content': [
                {'type': 'text', 'text': 'answer'}, {'type': 'thinking', 'text': 'private'},
                {'type': 'tool_result', 'content': 'private'}]})
            source.write_text('\n'.join(map(json.dumps, [row, response, dict(row, isMeta=True)])))
            data = [source.stat().st_mtime, *reader['read_chat'](source)]
            self.assertTrue(history.publish(data, root, dest))
            self.assertFalse(history.publish(data, root, dest))
            text = (dest / source.name).read_text()
            self.assertNotIn('private', text)
            records = [json.loads(s) for s in text.splitlines()]
            self.assertEqual([r['message']['content'] for r in records], ['question', 'answer'])
            self.assertTrue(all(r['sessionId'] == sid and r['cwd'] == str(root) for r in records))
            data[2] = '/export/../outside'
            with self.assertRaises(ValueError):
                history.publish(data, root, dest)
            source.write_text(json.dumps(dict(row, entrypoint='sdk-cli')))
            self.assertIsNone(reader['read_chat'](source))


class TestProfileAndScripts(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix', 'Bash installer')
    def test_dashboard_default_and_opt_out(self):
        import pty
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            script = root / 'setup-dashboard.sh'
            shutil.copyfile(REPO_ROOT / 'scripts' / script.name, script)
            (root / 'connect-wslg-dashboard.sh').write_text('echo installed\n')
            for args, answer, expected in [([], b'\n', True), ([], b'n\n', False),
                                           (['--without-dashboard'], b'\n', False),
                                           (['--with-dashboard'], b'n\n', True),
                                           (['--check'], b'\n', False)]:
                master, slave = pty.openpty()
                try:
                    os.write(master, answer)
                    result = subprocess.run(['bash', str(script), *args], stdin=slave, capture_output=True,
                                            check=True, timeout=4)
                    self.assertEqual(b'installed' in result.stdout, expected)
                finally:
                    os.close(master)
                    os.close(slave)

    def test_profile_py_list(self) -> None:
        res = subprocess.run(
            ["python3", str(REPO_ROOT / "profile.py"), "--list"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, msg=res.stderr)

    def test_shell_scripts_syntax(self) -> None:
        scripts = [
            REPO_ROOT / "setup.sh",
            REPO_ROOT / "direct/desktop/Start-Browser.sh",
            REPO_ROOT / "gnome-wslg/Open-Docker-App.sh",
            REPO_ROOT / "gnome-wslg/Open-Upstream-Docker-App.sh",
            REPO_ROOT / "scripts/connect-wslg-dashboard.sh",
        ]
        for script in scripts:
            res = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, msg=f"{script}: {res.stderr}")

    def test_connect_wslg_dashboard_profile_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, XDG_CONFIG_HOME=tmp)
            res = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts/connect-wslg-dashboard.sh"), "--profile-only"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            cfg_file = pathlib.Path(tmp) / "wslg-dashboard" / "config.json"
            self.assertTrue(cfg_file.is_file())
            text = cfg_file.read_text(encoding="utf-8")
            self.assertIn("custom:one-exit-claude", text)


if __name__ == "__main__":
    unittest.main()
