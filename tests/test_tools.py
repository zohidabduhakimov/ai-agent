import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.tools import (
    ToolRegistry,
    _DDGResultParser,
    _detect_image_extension,
    _generate_image_hf_space,
    _generate_image_pollinations,
    _gradio_sse_complete,
    _unwrap_ddg_url,
    adapt_uploaded_image,
    calculate,
    generate_image,
    get_current_datetime,
    list_sandbox_files,
    read_sandbox_file,
    remove_image_background,
    run_python,
    web_search,
    write_sandbox_file,
)


class ToolsTestCase(unittest.TestCase):
    def test_calculate_basic_and_math_functions(self) -> None:
        self.assertEqual(calculate("2 + 3 * 4")["result"], 14)
        self.assertEqual(calculate("sqrt(144) + factorial(5)")["result"], 132.0)
        res_pi = calculate("round(pi, 2)")
        self.assertTrue(res_pi["ok"])
        self.assertEqual(res_pi["result"], 3.14)

    def test_calculate_blocks_unsafe_expressions(self) -> None:
        for bad in ["__import__('os').system('echo hi')", "open('x')", "'abc'", "2 ** 5000", "factorial(5000)"]:
            res = calculate(bad)
            self.assertFalse(res["ok"], f"Expected failure for {bad}")

    def test_calculate_division_by_zero(self) -> None:
        res = calculate("10 / 0")
        self.assertFalse(res["ok"])
        self.assertIn("division by zero", res["error"].lower())

    def test_run_python_executes_and_tracks_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = Path(tmp)
            res = run_python(
                "print('salom', 6 * 7)\nwith open('out.txt', 'w', encoding='utf-8') as f:\n    f.write('ok')\n",
                sandbox_dir=sandbox,
                timeout_seconds=10,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["returncode"], 0)
            self.assertIn("salom 42", res["stdout"])
            self.assertEqual(res["changed_files"], ["out.txt"])

    def test_run_python_strips_api_keys_from_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = Path(tmp)
            with patch.dict(os.environ, {"GEMINI_API_KEY": "super-secret", "OPENAI_API_KEY": "sk-secret"}):
                res = run_python(
                    "import os; print(os.getenv('GEMINI_API_KEY', 'MISSING'), os.getenv('OPENAI_API_KEY', 'MISSING'))",
                    sandbox_dir=sandbox,
                    timeout_seconds=10,
                )
            self.assertTrue(res["ok"])
            self.assertEqual(res["stdout"].strip(), "MISSING MISSING")

    def test_run_python_enforces_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = Path(tmp)
            res = run_python("import time; time.sleep(3)", sandbox_dir=sandbox, timeout_seconds=1)
            self.assertFalse(res["ok"])
            self.assertIn("timed out", res["error"].lower())

    def test_sandbox_file_operations_and_path_traversal_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = Path(tmp)
            w = write_sandbox_file("notes/info.txt", "Salom dunyo", sandbox_dir=sandbox)
            self.assertTrue(w["ok"])
            r = read_sandbox_file("notes/info.txt", sandbox_dir=sandbox)
            self.assertTrue(r["ok"])
            self.assertEqual(r["content"], "Salom dunyo")

            listed = list_sandbox_files(sandbox_dir=sandbox)
            self.assertEqual([item["path"] for item in listed["files"]], ["notes/info.txt"])

            bad_read = read_sandbox_file("../outside.txt", sandbox_dir=sandbox)
            bad_write = write_sandbox_file("..\\outside.txt", "x", sandbox_dir=sandbox)
            self.assertFalse(bad_read["ok"])
            self.assertFalse(bad_write["ok"])

    def test_datetime_and_registry(self) -> None:
        dt = get_current_datetime()
        self.assertTrue(dt["ok"])
        self.assertIn("local_iso", dt)

        with tempfile.TemporaryDirectory() as tmp:
            reg = ToolRegistry(sandbox_dir=Path(tmp))
            res = reg.execute("calculate", {"expression": "15 * 3"})
            self.assertTrue(res["ok"])
            self.assertEqual(res["result"], 45)
            unknown = reg.execute("nonexistent", {})
            self.assertFalse(unknown["ok"])

    def test_web_search_parsing_and_wikipedia_fallback(self) -> None:
        self.assertEqual(
            _unwrap_ddg_url("//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa"),
            "https://example.com/a",
        )
        self.assertEqual(_unwrap_ddg_url("javascript:alert(1)"), "")

        parser = _DDGResultParser()
        parser.feed(
            '<a class="result__a" href="https://example.com/doc">Doc Title</a>'
            '<a class="result__snippet">Sample snippet text</a>'
        )
        self.assertEqual(len(parser.results), 1)
        self.assertEqual(parser.results[0]["title"], "Doc Title")
        self.assertEqual(parser.results[0]["snippet"], "Sample snippet text")

        with patch("app.tools._search_duckduckgo", side_effect=RuntimeError("offline")), patch(
            "app.tools._search_wikipedia",
            return_value=[{"title": "Toshkent", "url": "https://uz.wikipedia.org/wiki/Toshkent", "snippet": "Poytaxt"}],
        ):
            res = web_search("Toshkent")
            self.assertTrue(res["ok"])
            self.assertEqual(res["source"], "wikipedia")
            self.assertEqual(res["results"][0]["title"], "Toshkent")

    def test_generate_image_validation_success_and_fallback(self) -> None:
        fake_jpeg = b"\xff\xd8\xff\xe0" + b"x" * 300
        fake_png = b"\x89PNG\r\n\x1a\n" + b"x" * 300
        fake_webp = b"RIFF\x00\x00\x00\x00WEBP" + b"x" * 300

        self.assertEqual(_detect_image_extension(fake_jpeg), ".jpg")
        self.assertEqual(_detect_image_extension(fake_png), ".png")
        self.assertEqual(_detect_image_extension(fake_webp), ".webp")
        self.assertIsNone(_detect_image_extension(b"<html>error</html>"))
        self.assertIsNone(_detect_image_extension(b"\xff\xd8\xff\xe0short"))

        with tempfile.TemporaryDirectory() as tmp:
            images_dir = Path(tmp) / "generated_images"
            empty_res = generate_image("   ", images_dir=images_dir)
            self.assertFalse(empty_res["ok"])

            with patch("app.tools._generate_image_pollinations", return_value=(fake_jpeg, ".jpg")):
                ok_res = generate_image("red sports car on mountain road", aspect="landscape", images_dir=images_dir)
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["kind"], "raster")
            self.assertTrue(ok_res["image_url"].startswith("/api/images/img_"))
            self.assertTrue(ok_res["image_url"].endswith(".jpg"))
            saved_name = ok_res["image_url"].split("/")[-1]
            self.assertTrue((images_dir / saved_name).exists())

            with patch("app.tools._generate_image_pollinations", side_effect=RuntimeError("rate limit")), patch(
                "app.tools._generate_image_hf_space",
                side_effect=RuntimeError("404"),
            ):
                fb_res = generate_image("snowy mountains", images_dir=images_dir)
            self.assertTrue(fb_res["ok"])
            self.assertEqual(fb_res["kind"], "client_action")
            self.assertEqual(fb_res["client_action"], "generate_image")
            self.assertEqual(fb_res["prompt"], "snowy mountains")
            self.assertGreater(fb_res["width"], 0)
            self.assertGreater(fb_res["height"], 0)
            self.assertIn("robot", fb_res["note"].lower())

    def test_pollinations_and_hf_space_rotation(self) -> None:
        fake_jpeg = b"\xff\xd8\xff\xe0" + b"x" * 300
        seen_urls: list[str] = []

        def fake_poll_fetch(url: str, **_kwargs):
            seen_urls.append(url)
            if "model=flux" in url:
                raise RuntimeError("HTTP 402")
            return fake_jpeg

        with patch("app.tools._fetch_http_bytes", side_effect=fake_poll_fetch):
            out = _generate_image_pollinations("bmw car", 896, 512)
        self.assertEqual(out, (fake_jpeg, ".jpg"))
        self.assertEqual(len(seen_urls), 2)

        def fake_sse(base: str, endpoint: str, payload: dict, **_kwargs):
            if "black-forest-labs" in base:
                raise RuntimeError("ZeroGPU quota")
            return [{"url": f"{base}/gradio_api/file=/tmp/out.webp"}]

        with patch("app.tools._gradio_sse_complete", side_effect=fake_sse), patch(
            "app.tools._fetch_http_bytes", return_value=fake_jpeg
        ):
            hf_out = _generate_image_hf_space("mountain sunset", 896, 512)
        self.assertEqual(hf_out, (fake_jpeg, ".jpg"))

        with patch(
            "app.tools._fetch_http_bytes",
            side_effect=[b'{"event_id":"ev1"}', b'event: error\ndata: {"error":"busy"}\n\n'],
        ):
            with self.assertRaises(RuntimeError):
                _gradio_sse_complete("https://example.hf.space", "/infer", {"data": []})

    def test_remove_image_background_server_and_client_fallback(self) -> None:
        import base64
        fake_png = b"\x89PNG\r\n\x1a\n" + b"p" * 300
        b64_png = base64.b64encode(fake_png).decode("ascii")
        uploaded = [{"kind": "image", "name": "avatar.png", "mime_type": "image/png", "data": b64_png}]

        with tempfile.TemporaryDirectory() as tmp:
            images_dir = Path(tmp) / "generated_images"
            missing = remove_image_background(1, uploaded_images=[], images_dir=images_dir)
            self.assertFalse(missing["ok"])

            with patch("app.tools._remove_bg_hf_space", return_value=(fake_png, ".png")):
                ok_res = remove_image_background(1, uploaded_images=uploaded, images_dir=images_dir)
            self.assertTrue(ok_res["ok"])
            self.assertTrue(ok_res["transparent"])
            self.assertTrue(ok_res["image_url"].startswith("/api/images/img_"))
            self.assertTrue(ok_res["image_url"].endswith(".png"))

            with patch("app.tools._remove_bg_hf_space", side_effect=RuntimeError("busy")):
                cli_res = remove_image_background(1, uploaded_images=uploaded, images_dir=images_dir)
            self.assertTrue(cli_res["ok"])
            self.assertEqual(cli_res["client_action"], "remove_bg")
            self.assertEqual(cli_res["image_index"], 1)

    def test_adapt_uploaded_image_presets(self) -> None:
        uploaded = [{"kind": "image", "name": "cub.jpg", "mime_type": "image/jpeg", "data": "abc"}]
        missing = adapt_uploaded_image("laptop", uploaded_images=[])
        self.assertFalse(missing["ok"])

        res_laptop = adapt_uploaded_image("laptop", "blur_backdrop", 1, uploaded_images=uploaded)
        self.assertTrue(res_laptop["ok"])
        self.assertEqual(res_laptop["client_action"], "adapt_image")
        self.assertEqual((res_laptop["width"], res_laptop["height"]), (1920, 1080))
        self.assertEqual(res_laptop["fit_mode"], "blur_backdrop")

        res_phone = adapt_uploaded_image("phone", "cover", 1, uploaded_images=uploaded)
        self.assertTrue(res_phone["ok"])
        self.assertEqual((res_phone["width"], res_phone["height"]), (1080, 1920))
        self.assertEqual(res_phone["fit_mode"], "cover")


if __name__ == "__main__":
    unittest.main()
