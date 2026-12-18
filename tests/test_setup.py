"""No network, sudo, Ollama, Hermes or user data used in these tests."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

REPO=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("setup",REPO/"gpt-memory-setup.py")
s=importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


class SetupTests(unittest.TestCase):
    # Names from the official 1.15.1 download links, with synthetic HTTPS URLs:
    # the release has an amd64 deb, generic x86_64 AppImage and ARM64 AppImage.
    OBSIDIAN_ASSETS = {
        "obsidian_1.15.1_amd64.deb": "https://example.invalid/amd64.deb",
        "Obsidian-1.15.1.AppImage": "https://example.invalid/amd64.AppImage",
        "Obsidian-1.15.1-arm64.AppImage": "https://example.invalid/arm64.AppImage",
    }

    def test_obsidian_architecture_and_package_preference(self):
        assets = self.OBSIDIAN_ASSETS
        cases = [
            ("x86_64", True, "deb", "obsidian_1.15.1_amd64.deb"),
            ("aarch64", True, "appimage", "Obsidian-1.15.1-arm64.AppImage"),
            ("arm64", True, "appimage", "Obsidian-1.15.1-arm64.AppImage"),
            ("x86_64", False, "appimage", "Obsidian-1.15.1.AppImage"),
            ("aarch64", False, "appimage", "Obsidian-1.15.1-arm64.AppImage"),
        ]
        for arch, prefer_deb, kind, name in cases:
            with self.subTest(arch=arch, prefer_deb=prefer_deb):
                self.assertEqual(s.select_obsidian_asset(assets, arch, prefer_deb),
                                 (kind, name, assets[name]))
        future = dict(assets, **{"obsidian_1.15.1_arm64.deb": "https://example.invalid/arm64.deb"})
        self.assertEqual(s.select_obsidian_asset(future, "aarch64", True),
                         ("deb", "obsidian_1.15.1_arm64.deb", future["obsidian_1.15.1_arm64.deb"]))

    def test_obsidian_missing_and_ambiguous_assets_fail_closed(self):
        for assets, arch in (
            ({"obsidian_1.15.1_amd64.deb": "url", "Obsidian-1.15.1.AppImage": "url"}, "aarch64"),
            ({"Obsidian-1.15.1-armhf.AppImage": "url"}, "x86_64"),
            ({"Obsidian-1.15.1-arm64.AppImage": "url",
              "Obsidian-1.15.1-aarch64.AppImage": "url"}, "aarch64"),
            ({"obsidian_1.15.1_amd64.deb": "url",
              "obsidian_1.15.2_amd64.deb": "url", "Obsidian-1.15.1.AppImage": "url"}, "x86_64"),
            (self.OBSIDIAN_ASSETS, "riscv64"),
        ):
            with self.subTest(arch=arch, assets=list(assets)), self.assertRaises(RuntimeError):
                s.select_obsidian_asset(assets, arch, True)

    def test_obsidian_arm64_debian_falls_back_and_installs_launcher(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            binary = home/".local/bin"
            def fake_download(url, path):
                Path(path).write_bytes(b"mock ARM64 AppImage")
            with patch.object(s, "HOME", home), patch.object(s, "BIN", binary), \
                 patch.object(s, "executable", side_effect=lambda name: "/usr/bin/apt-get" if name == "apt-get" else None), \
                 patch.object(s.platform, "machine", return_value="aarch64"), \
                 patch.object(s, "confirm", return_value=True), \
                 patch.object(s, "github_release", return_value=self.OBSIDIAN_ASSETS), \
                 patch.object(s, "download", side_effect=fake_download) as download, \
                 patch.object(s, "run") as run:
                self.assertTrue(s.ensure_obsidian())
                run.assert_not_called()  # no sudo and no amd64 apt installation
                self.assertEqual(download.call_args.args[0], self.OBSIDIAN_ASSETS["Obsidian-1.15.1-arm64.AppImage"])
                app = home/".local/opt/obsidian/Obsidian.AppImage"
                self.assertEqual(app.read_bytes(), b"mock ARM64 AppImage")
                self.assertTrue(os.access(app, os.X_OK))
                self.assertTrue(os.access(binary/"obsidian", os.X_OK))
                self.assertIn('exec "$HOME/.local/opt/obsidian/Obsidian.AppImage" "$@"',
                              (binary/"obsidian").read_text())
                self.assertTrue((home/".local/share/applications/gpt-memory-obsidian.desktop").is_file())
                # Existing image is never overwritten when its launcher is missing.
                (binary/"obsidian").unlink()
                with self.assertRaises(RuntimeError):
                    s.ensure_obsidian()
                self.assertEqual(app.read_bytes(), b"mock ARM64 AppImage")
                self.assertEqual(download.call_count, 1)

    def test_obsidian_x86_64_debian_still_installs_deb_and_failure_stops(self):
        def fake_download(url, path):
            Path(path).write_bytes(b"mock deb")
        with patch.object(s, "executable", side_effect=lambda name: "/usr/bin/apt-get" if name == "apt-get" else None), \
             patch.object(s.platform, "machine", return_value="x86_64"), \
             patch.object(s, "confirm", return_value=True), \
             patch.object(s, "github_release", return_value=self.OBSIDIAN_ASSETS), \
             patch.object(s, "download", side_effect=fake_download) as download, \
             patch.object(s, "run") as run:
            self.assertTrue(s.ensure_obsidian())
            self.assertEqual(run.call_args.args[:3], ("sudo", "apt-get", "install"))
            self.assertEqual(Path(run.call_args.args[3]).name, "obsidian_1.15.1_amd64.deb")
            run.side_effect = subprocess.CalledProcessError(1, "apt-get")
            with self.assertRaises(subprocess.CalledProcessError):
                s.ensure_obsidian()
            self.assertEqual(download.call_count, 2)
            self.assertTrue(all(call.args[0].endswith(".deb") for call in download.call_args_list))

    def test_obsidian_existing_and_arch_paths_unchanged(self):
        for commands, expected in (({"obsidian"}, None), ({"pacman"}, ("sudo", "pacman", "-S", "--needed", "obsidian"))):
            with self.subTest(commands=commands), \
                 patch.object(s, "executable", side_effect=lambda name: "/usr/bin/"+name if name in commands else None), \
                 patch.object(s, "confirm", return_value=True), \
                 patch.object(s, "github_release") as release, \
                 patch.object(s, "run") as run:
                self.assertTrue(s.ensure_obsidian())
                release.assert_not_called()
                if expected is None:
                    run.assert_not_called()
                else:
                    run.assert_called_once_with(*expected)

    def test_model_validation(self):
        self.assertEqual(s.model_name("qwen3-vl:8b-instruct"),"qwen3-vl:8b-instruct")
        self.assertEqual(s.model_name("test-model"),"test-model:latest")
        for bad in ("foo:cloud","../foo","foo\nPARAMETER num_ctx 1","foo-cloud:latest"):
            with self.assertRaises(RuntimeError):
                s.model_name(bad)
        good={"capabilities":["completion","tools"],"model_info":{"qwen.context_length":262144},
              "details":{"format":"gguf"},"parameters":"num_ctx 65536\ntemperature 0.3"}
        with patch.object(s,"ollama",return_value=good):
            self.assertTrue(s.configured_context(s.model_info(s.MODEL)))
        for bad in (dict(good,remote_model="cloud"),dict(good,capabilities=["completion"]),
                    dict(good,model_info={"qwen.context_length":32768})):
            with patch.object(s,"ollama",return_value=bad), self.assertRaises(RuntimeError):
                s.model_info(s.MODEL)

    def test_reuse_alias_without_pull(self):
        with patch.object(s,"tags",return_value=[{"name":s.MODEL}]), \
             patch.object(s,"model_info",return_value={"parameters":"num_ctx 65536"}), \
             patch.object(s,"run") as run:
            self.assertEqual(s.choose_model(),s.MODEL)
            run.assert_not_called()

    def test_profile_route_safe(self):
        cfg=s.new_local_config({})
        with patch.dict(os.environ,{"OPENAI_BASE_URL":""}):
            self.assertTrue(s.route_ok(cfg))
        with patch.dict(os.environ,{"OPENAI_BASE_URL":"https://example.invalid/v1"}):
            self.assertFalse(s.route_ok(cfg))
        cfg["fallback_providers"]=[{"provider":"cloud"}]
        with patch.dict(os.environ,{"OPENAI_BASE_URL":""}):
            self.assertFalse(s.route_ok(cfg))

    def test_fresh_mcp_idempotence_conflict(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML unavailable")
        with tempfile.TemporaryDirectory() as td, patch.object(s,"hermes") as hermes:
            cfg=Path(td)/"config.yaml"
            original={"mcp_servers":{"unrelated":{"command":"test","args":[]}}}
            s.write_config(cfg,original)
            servers={"zarzor-knowledge-search":"knowledge-search.py"}
            s.mcp_config(cfg,servers,new=True)
            state=s.yaml_config(cfg)
            self.assertEqual(state["mcp_servers"]["unrelated"],original["mcp_servers"]["unrelated"])
            self.assertEqual(state["mcp_servers"]["zarzor-knowledge-search"]["args"],[str(s.APP/"knowledge-search.py"),"--serve"])
            old=cfg.read_bytes()
            s.mcp_config(cfg,servers,new=False)
            self.assertEqual(cfg.read_bytes(),old)
            self.assertFalse(any(call.args[:2]==("mcp","add") for call in hermes.call_args_list))
            state["mcp_servers"]["zarzor-knowledge-search"]["args"]=["wrong"]
            s.write_config(cfg,state)
            old=cfg.read_bytes()
            with self.assertRaises(RuntimeError):
                s.mcp_config(cfg,servers)
            self.assertEqual(cfg.read_bytes(),old)

    def test_guidance_append_once_and_preserve_persona(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            soul=root/"SOUL.md"
            soul.write_text("My existing persona")
            s.guidance(soul,root/"skills")
            first=soul.read_bytes()
            self.assertTrue(first.startswith(b"My existing persona"))
            self.assertEqual((root/"SOUL.md.gpt-memory-original").read_text(),"My existing persona")
            self.assertTrue((root/"skills/gpt-memory/SKILL.md").is_file())
            s.guidance(soul,root/"skills")
            self.assertEqual(soul.read_bytes(),first)

    @unittest.skipIf(os.geteuid()==0,"runtime restore intentionally rejects root")
    def test_isolated_runtime_restore(self):
        with tempfile.TemporaryDirectory(prefix="gpt-memory-test-") as td:
            home=Path(td)
            vault=home/"vault"
            vault.mkdir()
            profile=home/".hermes/profiles/zarzor-obsidian"
            profile.mkdir(parents=True)
            (profile/"config.yaml").write_text("{}")
            env=dict(os.environ,HOME=td,XDG_DATA_HOME=str(home/".local/share"),XDG_CONFIG_HOME=str(home/".config"),PYTHONDONTWRITEBYTECODE="1")
            args=[s.PY,"-B",str(REPO/"gpt-memory-export.py"),"--install-runtime",
                  "--repo",str(REPO),"--vault",str(vault),"--browser-hosts"]
            for _ in range(2):
                result=subprocess.run(args,env=env,capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
            app=home/".local/share/zarzor-ai-brain"
            cfg=json.loads((app/"config.json").read_text())
            self.assertEqual(cfg["vault"],str(vault))
            self.assertFalse(cfg["allow_vault_read"])
            source=vault/"AI-Brain/06-System/System-Map.md"
            source.write_text("Existing personal note")
            host=home/".config/chromium/NativeMessagingHosts/io.zarzor.chatgpt_sync.json"
            host_data=json.loads(host.read_text())
            host_data["description"]="Existing display label"
            host.write_text(json.dumps(host_data))
            result=subprocess.run(args,env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(source.read_text(),"Existing personal note")
            self.assertEqual(json.loads(host.read_text())["description"],"Existing display label")
            host_data["allowed_origins"]=["chrome-extension://different/"]
            host.write_text(json.dumps(host_data))
            result=subprocess.run(args,env=env,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(source.read_text(),"Existing personal note")


if __name__=="__main__":
    unittest.main()
