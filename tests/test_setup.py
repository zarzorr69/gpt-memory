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
