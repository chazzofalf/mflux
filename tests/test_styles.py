import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PIL import Image

import mflux_studio.cli as cli
from mflux_studio.styles import (
    STYLES,
    Style,
    build_prompt,
    get_style,
    load_style_file,
    parse_json_style,
    parse_markdown_style,
    style_names,
    temporary_style,
)


class _FakeResult:
    returncode = 0


class TestStyles(unittest.TestCase):
    EXPECTED = {
        "ancient_carving", "anime", "currency", "gold_coin",
        "grayscale_photo", "illustration", "line_art", "photo", "pixar",
        "simpsons", "sketch", "stained_glass",
    }

    def test_all_expected_styles_present(self):
        self.assertEqual(set(style_names()), self.EXPECTED)
        self.assertEqual(set(STYLES), self.EXPECTED)

    def test_every_style_has_nonempty_fragments(self):
        for name, style in STYLES.items():
            with self.subTest(name=name):
                self.assertTrue(style.positive.strip())
                self.assertTrue(style.negative.strip())
                # Fragments are stored normalized: no leading comma/period.
                self.assertFalse(style.positive.startswith((",", ".")))
                self.assertFalse(style.negative.startswith((",", ".")))

    def test_get_style_unknown_raises_with_valid_names(self):
        with self.assertRaises(ValueError) as ctx:
            get_style("watercolor")
        message = str(ctx.exception)
        self.assertIn("watercolor", message)
        for name in self.EXPECTED:
            self.assertIn(name, message)

    def test_build_prompt_uses_template_and_negative(self):
        style = get_style("pixar")
        prompt, negative = build_prompt(style)
        self.assertTrue(prompt.startswith(
            "Restyle this image in the following style, preserving the "
            "subject, composition, pose, and layout: "))
        self.assertIn("Pixar animation style", prompt)
        self.assertEqual(negative, style.negative)


class TestRunStyle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input_path = os.path.join(self.tmp.name, "input.png")
        Image.new("RGB", (320, 240), color="red").save(self.input_path)
        self.output_base = os.path.join(self.tmp.name, "out")

    def _base_opts(self, **overrides):
        opts = {
            "mode": "style", "prompt": "", "file": "", "device": "",
            "image_paths": "", "image_path": self.input_path,
            "output": self.output_base, "seed": "42",
            "num_images": "1", "style": "pixar", "resolution": "2x",
        }
        opts.update(overrides)
        return opts

    def _run(self, opts):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.run_style(opts)
        return run

    def test_invokes_edit_model_at_input_size(self):
        run = self._run(self._base_opts())
        self.assertEqual(run.call_count, 1)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-qwen-edit")
        self.assertEqual(cmd[cmd.index("--model") + 1],
                         "mflux-community/qwen-image-edit-2511-mflux-bf16")
        self.assertEqual(cmd[cmd.index("--base-model") + 1], "qwen-image-edit")
        self.assertEqual(cmd[cmd.index("--image-paths") + 1], self.input_path)
        self.assertEqual(cmd[cmd.index("--width") + 1], "320")
        self.assertEqual(cmd[cmd.index("--height") + 1], "240")
        self.assertEqual(cmd[cmd.index("--steps") + 1], "40")
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "4")
        self.assertEqual(cmd[cmd.index("--seed") + 1], "42")
        self.assertTrue(cmd[cmd.index("--output") + 1].startswith(self.output_base))
        self.assertTrue(cmd[cmd.index("--output") + 1].endswith(".png"))

    def test_prompt_and_negative_prompt_from_style(self):
        run = self._run(self._base_opts(style="sketch"))
        cmd = run.call_args.args[0]
        prompt, negative = build_prompt(get_style("sketch"))
        self.assertEqual(cmd[cmd.index("--prompt") + 1], prompt)
        self.assertEqual(cmd[cmd.index("--negative-prompt") + 1], negative)

    def test_missing_style_dies(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(style=""))
        self.assertEqual(ctx.exception.code, 1)

    def test_unknown_style_dies(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(style="watercolor"))
        self.assertEqual(ctx.exception.code, 1)

    def test_missing_input_image_dies(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(image_path=os.path.join(self.tmp.name, "nope.png")))
        self.assertEqual(ctx.exception.code, 1)

    def test_seed_conflict_with_multiple_images(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(num_images="2"))
        self.assertEqual(ctx.exception.code, 1)

    def test_multiple_images_runs_each(self):
        run = self._run(self._base_opts(seed="", num_images="2"))
        self.assertEqual(run.call_count, 2)


class TestDevicePresets(unittest.TestCase):
    EXPECTED = {
        "square": (1328, 1328),
        "ipad": (1472, 1104),
        "mac_book_pro": (1584, 1056),
        "monitor_laptop": (1664, 928),
        "phone": (928, 1664),
    }

    def test_presets_match_expand_sizes(self):
        self.assertEqual(cli.DEVICE_PRESETS, self.EXPECTED)

    def test_square_is_the_original_generate_resolution(self):
        self.assertEqual(cli.DEVICE_PRESETS["square"],
                         (cli.GEN_WIDTH, cli.GEN_HEIGHT))

    def test_lookup_canonical_and_aliases(self):
        for name, size in self.EXPECTED.items():
            self.assertEqual(cli.lookup_device_preset(name), size)
        for alias, canonical in (
            ("mac-book-pro", "mac_book_pro"),
            ("macbook_pro", "mac_book_pro"),
            ("macbook-pro", "mac_book_pro"),
            ("monitor-laptop", "monitor_laptop"),
        ):
            self.assertEqual(cli.lookup_device_preset(alias), self.EXPECTED[canonical])

    def test_lookup_unknown_or_empty_is_none(self):
        self.assertIsNone(cli.lookup_device_preset(""))
        self.assertIsNone(cli.lookup_device_preset("tablet"))

    def test_parse_args_device_and_alias_flags(self):
        for flag, key in (("--device", "device"), ("--size", "size"), ("--preset", "preset")):
            with self.subTest(flag=flag):
                opts = cli.parse_args(["--mode", "generate", flag, "phone"])
                self.assertEqual(opts[key], "phone")
                self.assertEqual(cli.opts_device(opts), "phone")


class TestRunGenerate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output_base = os.path.join(self.tmp.name, "out")

    def _base_opts(self, **overrides):
        opts = {
            "mode": "generate", "prompt": "a watercolor fox", "file": "",
            "device": "", "size": "", "preset": "", "image_paths": "",
            "image_path": "", "output": self.output_base, "seed": "42",
            "num_images": "1", "style": "", "style_file": "",
            "resolution": "2x",
        }
        opts.update(overrides)
        return opts

    def _run(self, opts):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.run_generate(opts)
        return run

    def test_default_size_without_device(self):
        run = self._run(self._base_opts())
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-qwen")
        self.assertEqual(cmd[cmd.index("--width") + 1], "1328")
        self.assertEqual(cmd[cmd.index("--height") + 1], "1328")
        self.assertEqual(cmd[cmd.index("--steps") + 1], "50")
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "4.0")
        self.assertEqual(cmd[cmd.index("--seed") + 1], "42")

    def test_each_device_preset(self):
        for name, (width, height) in TestDevicePresets.EXPECTED.items():
            with self.subTest(device=name):
                run = self._run(self._base_opts(device=name))
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[cmd.index("--width") + 1], str(width))
                self.assertEqual(cmd[cmd.index("--height") + 1], str(height))

    def test_device_aliases(self):
        for alias, (width, height) in (
            ("mac-book-pro", (1584, 1056)),
            ("macbook-pro", (1584, 1056)),
            ("monitor-laptop", (1664, 928)),
        ):
            with self.subTest(device=alias):
                run = self._run(self._base_opts(device=alias))
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[cmd.index("--width") + 1], str(width))
                self.assertEqual(cmd[cmd.index("--height") + 1], str(height))

    def test_size_and_preset_flag_aliases(self):
        for key, name, (width, height) in (
            ("size", "phone", (928, 1664)),
            ("preset", "ipad", (1472, 1104)),
        ):
            with self.subTest(**{key: name}):
                run = self._run(self._base_opts(**{key: name}))
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[cmd.index("--width") + 1], str(width))
                self.assertEqual(cmd[cmd.index("--height") + 1], str(height))

    def test_unknown_device_dies_without_running(self):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
                cli.run_generate(self._base_opts(device="tablet"))
        self.assertEqual(ctx.exception.code, 1)
        run.assert_not_called()

    def test_main_dispatches_generate_with_device(self):
        with mock.patch.object(cli, "run_command", return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.main(["--mode", "generate", "--prompt", "a fox",
                          "--device", "phone", "--output", self.output_base,
                          "--seed", "42"])
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--width") + 1], "928")
        self.assertEqual(cmd[cmd.index("--height") + 1], "1664")

    def test_expand_still_uses_shared_preset(self):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.run_expand(self._base_opts(
                    mode="expand", device="phone",
                    image_paths=os.path.join(self.tmp.name, "in.png"),
                    num_images="1"))
        self.assertEqual(run.call_count, 2)
        prep_cmd, edit_cmd = run.call_args_list[0].args[0], run.call_args_list[1].args[0]
        self.assertEqual(prep_cmd[prep_cmd.index("--width") + 1], "928")
        self.assertEqual(prep_cmd[prep_cmd.index("--height") + 1], "1664")
        self.assertEqual(edit_cmd[edit_cmd.index("--width") + 1], "928")
        self.assertEqual(edit_cmd[edit_cmd.index("--height") + 1], "1664")

    def test_expand_square_uses_generate_default_size(self):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.run_expand(self._base_opts(
                    mode="expand", device="square",
                    image_paths=os.path.join(self.tmp.name, "in.png"),
                    num_images="1"))
        self.assertEqual(run.call_count, 2)
        prep_cmd, edit_cmd = run.call_args_list[0].args[0], run.call_args_list[1].args[0]
        for cmd in (prep_cmd, edit_cmd):
            self.assertEqual(cmd[cmd.index("--width") + 1], "1328")
            self.assertEqual(cmd[cmd.index("--height") + 1], "1328")


MARKDOWN_STYLE = """\
# my_style
## Positive Prompt
```
watercolor wash, soft edges
```
## Negative Prompt
```
photorealistic, 3d render
```
"""

JSON_STYLE = """\
{
    "name": "my_style",
    "positive_prompt": "watercolor wash, soft edges",
    "negative": "photorealistic, 3d render"
}
"""


class TestParseMarkdownStyle(unittest.TestCase):
    def test_parses_name_and_fenced_prompts(self):
        name, style = parse_markdown_style(MARKDOWN_STYLE)
        self.assertEqual(name, "my_style")
        self.assertEqual(style.positive, "watercolor wash, soft edges")
        self.assertEqual(style.negative, "photorealistic, 3d render")

    def test_multiline_prompts_and_language_tag(self):
        text = ("# multi\n## Positive Prompt\n```text\nline one\nline two\n```\n"
                "## Negative Prompt\n```\nno\n```\n")
        name, style = parse_markdown_style(text)
        self.assertEqual(name, "multi")
        self.assertEqual(style.positive, "line one\nline two")

    def test_headings_case_insensitive(self):
        text = MARKDOWN_STYLE.replace("Positive Prompt", "positive prompt") \
                             .replace("Negative Prompt", "NEGATIVE PROMPT")
        self.assertEqual(parse_markdown_style(text)[0], "my_style")

    def test_unfenced_prompts_fallback(self):
        text = "# plain\n## Positive Prompt\nsome positive\n## Negative Prompt\nsome negative\n"
        _, style = parse_markdown_style(text)
        self.assertEqual(style.positive, "some positive")
        self.assertEqual(style.negative, "some negative")

    def test_missing_name_raises(self):
        with self.assertRaises(ValueError):
            parse_markdown_style(MARKDOWN_STYLE.split("\n", 1)[1])

    def test_missing_negative_raises(self):
        with self.assertRaises(ValueError):
            parse_markdown_style("# x\n## Positive Prompt\n```\npos\n```\n")

    def test_empty_prompt_raises(self):
        with self.assertRaises(ValueError):
            parse_markdown_style("# x\n## Positive Prompt\n```\n```\n"
                                 "## Negative Prompt\n```\nneg\n```\n")


class TestParseJsonStyle(unittest.TestCase):
    def test_parses_fields(self):
        name, style = parse_json_style(JSON_STYLE)
        self.assertEqual(name, "my_style")
        self.assertEqual(style.positive, "watercolor wash, soft edges")
        self.assertEqual(style.negative, "photorealistic, 3d render")

    def test_alias_keys_accepted(self):
        name, style = parse_json_style(
            '{"name": "alias", "positive": "pos", "negative_prompt": "neg"}')
        self.assertEqual((name, style), ("alias", Style("pos", "neg")))

    def test_invalid_json_raises(self):
        with self.assertRaises(ValueError):
            parse_json_style("{not json")

    def test_non_object_raises(self):
        with self.assertRaises(ValueError):
            parse_json_style('["name"]')

    def test_missing_or_empty_field_raises(self):
        for text in (
            '{"positive_prompt": "pos", "negative": "neg"}',
            '{"name": "x", "negative": "neg"}',
            '{"name": "x", "positive_prompt": "pos"}',
            '{"name": "x", "positive_prompt": "  ", "negative": "neg"}',
            '{"name": "x", "positive_prompt": 42, "negative": "neg"}',
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_json_style(text)


class TestLoadStyleFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _write(self, filename, text):
        path = os.path.join(self.tmp.name, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_dispatches_on_extension(self):
        name, style = load_style_file(self._write("s.md", MARKDOWN_STYLE))
        self.assertEqual((name, style.positive), ("my_style", "watercolor wash, soft edges"))
        name, style = load_style_file(self._write("s.markdown", MARKDOWN_STYLE))
        self.assertEqual(name, "my_style")
        name, style = load_style_file(self._write("s.json", JSON_STYLE))
        self.assertEqual((name, style.negative), ("my_style", "photorealistic, 3d render"))

    def test_unsupported_extension_raises(self):
        with self.assertRaises(ValueError):
            load_style_file(self._write("s.txt", MARKDOWN_STYLE))

    def test_missing_file_raises_os_error(self):
        with self.assertRaises(OSError):
            load_style_file(os.path.join(self.tmp.name, "nope.md"))


class TestStyleExamples(unittest.TestCase):
    EXPECTED = {
        "watercolor_professional", "oil_painting_van_gogh",
        "nes_1980s_raster", "apple_ii_green_screen",
        "aerial_flower_garden", "crayon_child_drawing",
        "play_doh_sculpture", "funko_pop_oil_painting",
        "funko_pop_oil_painting_fixed_for_zethana",
        "funko_pop_oil_painting_zethana",
        "sky_cloud_drawing", "chalk_sidewalk_drawing",
        "psychedelic_visionary_sacred_geometry",
    }
    EXAMPLES = Path(__file__).resolve().parent.parent / "style_examples"

    def test_all_examples_present_in_both_formats(self):
        self.assertEqual({p.stem for p in self.EXAMPLES.glob("*.md")}, self.EXPECTED)
        self.assertEqual({p.stem for p in self.EXAMPLES.glob("*.json")}, self.EXPECTED)

    def test_markdown_and_json_versions_agree(self):
        for name in self.EXPECTED:
            with self.subTest(name=name):
                md = load_style_file(self.EXAMPLES / f"{name}.md")
                js = load_style_file(self.EXAMPLES / f"{name}.json")
                # Internal name matches the filename, and both formats
                # carry identical positive/negative prompts.
                self.assertEqual(md, js)
                self.assertEqual(md[0], name)
                self.assertTrue(md[1].positive.strip())
                self.assertTrue(md[1].negative.strip())


class TestTemporaryStyle(unittest.TestCase):
    def test_registered_then_removed(self):
        with temporary_style("temp_style", Style("pos", "neg")):
            self.assertIn("temp_style", style_names())
            self.assertEqual(get_style("temp_style"), Style("pos", "neg"))
        self.assertNotIn("temp_style", style_names())
        with self.assertRaises(ValueError):
            get_style("temp_style")

    def test_shadowing_builtin_is_restored(self):
        original = STYLES["pixar"]
        with temporary_style("pixar", Style("pos", "neg")):
            self.assertEqual(get_style("pixar"), Style("pos", "neg"))
        self.assertIs(STYLES["pixar"], original)

    def test_restored_on_exception(self):
        with self.assertRaises(RuntimeError), temporary_style("boom", Style("p", "n")):
            raise RuntimeError
        self.assertNotIn("boom", STYLES)


class TestRunFreeformStyle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input_path = os.path.join(self.tmp.name, "input.png")
        Image.new("RGB", (320, 240), color="red").save(self.input_path)
        self.output_base = os.path.join(self.tmp.name, "out")

    def _base_opts(self, **overrides):
        opts = {
            "mode": "style-markdown", "prompt": "", "file": "", "device": "",
            "image_paths": "", "image_path": self.input_path,
            "output": self.output_base, "seed": "42",
            "num_images": "1", "style": "", "style_file": "",
            "resolution": "2x",
        }
        opts.update(overrides)
        return opts

    def _write(self, filename, text):
        path = os.path.join(self.tmp.name, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def _run(self, runner, opts):
        with mock.patch.object(cli, "run_command",
                                return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                runner(opts)
        return run

    def _assert_style_command(self, run, style):
        self.assertEqual(run.call_count, 1)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-qwen-edit")
        prompt, negative = build_prompt(style)
        self.assertEqual(cmd[cmd.index("--prompt") + 1], prompt)
        self.assertEqual(cmd[cmd.index("--negative-prompt") + 1], negative)
        self.assertEqual(cmd[cmd.index("--width") + 1], "320")

    def test_markdown_mode(self):
        path = self._write("style.md", MARKDOWN_STYLE)
        run = self._run(cli.run_style_markdown,
                        self._base_opts(style_file=path))
        self._assert_style_command(
            run, Style("watercolor wash, soft edges", "photorealistic, 3d render"))
        # Temporary: the loaded style must not leak into the registry.
        self.assertNotIn("my_style", STYLES)

    def test_json_mode(self):
        path = self._write("style.json", JSON_STYLE)
        run = self._run(cli.run_style_json, self._base_opts(style_file=path))
        self._assert_style_command(
            run, Style("watercolor wash, soft edges", "photorealistic, 3d render"))
        self.assertNotIn("my_style", STYLES)

    def test_style_mode_with_style_file_dispatches_on_extension(self):
        for filename, text in (("style.md", MARKDOWN_STYLE), ("style.json", JSON_STYLE)):
            with self.subTest(filename=filename):
                run = self._run(cli.run_style,
                                self._base_opts(mode="style", style_file=self._write(filename, text)))
                self.assertEqual(run.call_count, 1)

    def test_missing_style_file_dies(self):
        for runner in (cli.run_style_markdown, cli.run_style_json):
            with self.subTest(runner=runner.__name__), \
                    self.assertRaises(SystemExit), redirect_stdout(StringIO()):
                runner(self._base_opts(style_file=""))

    def test_unreadable_style_file_dies(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_style_markdown(
                self._base_opts(style_file=os.path.join(self.tmp.name, "nope.md")))

    def test_malformed_style_file_dies_and_leaves_registry_unchanged(self):
        before = dict(STYLES)
        path = self._write("bad.json", "{oops")
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_style_json(self._base_opts(style_file=path))
        self.assertEqual(STYLES, before)

    def test_parse_args_style_file(self):
        opts = cli.parse_args(["--mode", "style-json", "--style-file", "s.json"])
        self.assertEqual(opts["style_file"], "s.json")
        self.assertEqual(opts["mode"], "style-json")

    def test_main_dispatches_freeform_modes(self):
        path = self._write("style.md", MARKDOWN_STYLE)
        with mock.patch.object(cli, "run_command", return_value=_FakeResult()):
            with redirect_stdout(StringIO()):
                cli.main(["--mode", "style-markdown", "--style-file", path,
                          "--image-path", self.input_path,
                          "--output", self.output_base, "--seed", "42"])


class TestTurboMode(unittest.TestCase):
    """--turbo: 8-step Lightning LoRA, guidance 1.0, draft quality."""

    GENERATE_LORA = ("lightx2v/Qwen-Image-2512-Lightning:"
                     "Qwen-Image-2512-Lightning-8steps-V1.0-bf16.safetensors")
    EDIT_LORA = ("lightx2v/Qwen-Image-Edit-2511-Lightning:"
                 "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input_path = os.path.join(self.tmp.name, "input.png")
        Image.new("RGB", (320, 240), color="red").save(self.input_path)
        self.output_base = os.path.join(self.tmp.name, "out")

    def _opts(self, **overrides):
        opts = {
            "mode": "generate", "prompt": "a watercolor fox", "file": "",
            "device": "", "size": "", "preset": "", "image_paths": "",
            "image_path": self.input_path, "output": self.output_base,
            "seed": "42", "num_images": "1", "style": "", "style_file": "",
            "resolution": "2x", "turbo": True,
        }
        opts.update(overrides)
        return opts

    def _run(self, runner, opts):
        with mock.patch.object(cli, "run_command",
                                return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                runner(opts)
        return run

    def _assert_turbo_command(self, cmd, expected_lora):
        self.assertEqual(cmd.count("--lora"), 1)
        self.assertEqual(cmd[cmd.index("--lora") + 1], expected_lora)
        self.assertEqual(cmd.count("--steps"), 1)
        self.assertEqual(cmd[cmd.index("--steps") + 1], "8")
        self.assertEqual(cmd.count("--guidance"), 1)
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "1.0")

    def test_lora_constants_match_base_models(self):
        self.assertEqual(cli.TURBO_LORAS, {
            "generate": self.GENERATE_LORA, "edit": self.EDIT_LORA})
        self.assertEqual(cli.TURBO_STEPS, "8")
        self.assertEqual(cli.TURBO_GUIDANCE, "1.0")

    def test_parse_args_turbo_defaults_off(self):
        self.assertIs(cli.parse_args(["--mode", "generate"])["turbo"], False)
        opts = cli.parse_args(["--mode", "generate", "--turbo"])
        self.assertIs(opts["turbo"], True)

    def test_generate_turbo_uses_2512_lightning_lora(self):
        run = self._run(cli.run_generate, self._opts())
        self.assertEqual(run.call_count, 1)
        self._assert_turbo_command(run.call_args.args[0], self.GENERATE_LORA)
        self.assertEqual(run.call_args.args[0][0], "mflux-generate-qwen")

    def test_generate_without_turbo_has_no_lora(self):
        run = self._run(cli.run_generate, self._opts(turbo=False))
        cmd = run.call_args.args[0]
        self.assertNotIn("--lora", cmd)
        self.assertEqual(cmd[cmd.index("--steps") + 1], "50")
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "4.0")

    def test_expand_turbo_uses_2511_lightning_lora_on_edit_only(self):
        run = self._run(cli.run_expand, self._opts(
            mode="expand", device="phone", image_paths=self.input_path,
            num_images="1"))
        self.assertEqual(run.call_count, 2)
        prep_cmd, edit_cmd = (c.args[0] for c in run.call_args_list)
        # Pre-padding is not a generation: no LoRA, no sampling args.
        self.assertNotIn("--lora", prep_cmd)
        self._assert_turbo_command(edit_cmd, self.EDIT_LORA)
        self.assertEqual(edit_cmd[0], "mflux-generate-qwen-edit")

    def test_style_turbo_uses_2511_lightning_lora(self):
        run = self._run(cli.run_style, self._opts(mode="style", style="pixar"))
        self.assertEqual(run.call_count, 1)
        self._assert_turbo_command(run.call_args.args[0], self.EDIT_LORA)

    def test_style_json_turbo_uses_2511_lightning_lora(self):
        path = os.path.join(self.tmp.name, "style.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(JSON_STYLE)
        run = self._run(cli.run_style_json, self._opts(
            mode="style-json", style_file=path))
        self.assertEqual(run.call_count, 1)
        self._assert_turbo_command(run.call_args.args[0], self.EDIT_LORA)

    def test_upscale_rejects_turbo(self):
        with mock.patch.object(cli, "run_command",
                                return_value=_FakeResult()) as run:
            with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
                cli.run_upscale(self._opts(mode="upscale",
                                            image_path=self.input_path))
        self.assertEqual(ctx.exception.code, 1)
        run.assert_not_called()

    def test_main_dispatches_generate_with_turbo(self):
        with mock.patch.object(cli, "run_command",
                                return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.main(["--mode", "generate", "--prompt", "a fox",
                          "--output", self.output_base, "--seed", "42",
                          "--turbo"])
        self._assert_turbo_command(run.call_args.args[0], self.GENERATE_LORA)


class TestZImageMode(unittest.TestCase):
    """--zImage: Tongyi-MAI/Z-Image (50 steps, guidance 4.0); with --turbo,
    Tongyi-MAI/Z-Image-Turbo (9 steps, minimum guidance 0.0, no LoRA)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input_path = os.path.join(self.tmp.name, "input.png")
        Image.new("RGB", (320, 240), color="red").save(self.input_path)
        self.output_base = os.path.join(self.tmp.name, "out")

    def _opts(self, **overrides):
        opts = {
            "mode": "generate", "prompt": "a watercolor fox", "file": "",
            "device": "", "size": "", "preset": "", "image_paths": "",
            "image_path": self.input_path, "output": self.output_base,
            "seed": "42", "num_images": "1", "style": "", "style_file": "",
            "resolution": "2x", "turbo": False, "z_image": True,
        }
        opts.update(overrides)
        return opts

    def _run(self, runner, opts):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                runner(opts)
        return run

    def test_variant_constants(self):
        self.assertEqual(cli.ZIMAGE_VARIANTS, {
            "base": {
                "command": "mflux-generate-z-image",
                "model": "Tongyi-MAI/Z-Image",
                "base_model": "z-image",
                "steps": "50",
                "guidance": "4.0",
            },
            "turbo": {
                "command": "mflux-generate-z-image-turbo",
                "model": "Tongyi-MAI/Z-Image-Turbo",
                "base_model": "z-image-turbo",
                "steps": "9",
                "guidance": "0.0",
            },
        })

    def test_zimage_settings_selects_variant(self):
        self.assertIsNone(cli.zimage_settings(self._opts(z_image=False)))
        self.assertEqual(cli.zimage_settings(self._opts())["model"],
                         "Tongyi-MAI/Z-Image")
        self.assertEqual(
            cli.zimage_settings(self._opts(turbo=True))["model"],
            "Tongyi-MAI/Z-Image-Turbo")

    def test_parse_args_zimage_defaults_off(self):
        self.assertIs(cli.parse_args(["--mode", "generate"])["z_image"], False)
        for flag in ("--zImage", "--z-image", "--zimage"):
            with self.subTest(flag=flag):
                self.assertIs(
                    cli.parse_args(["--mode", "generate", flag])["z_image"], True)

    def test_generate_zimage_base(self):
        run = self._run(cli.run_generate, self._opts())
        self.assertEqual(run.call_count, 1)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-z-image")
        self.assertEqual(cmd[cmd.index("--model") + 1], "Tongyi-MAI/Z-Image")
        self.assertEqual(cmd[cmd.index("--base-model") + 1], "z-image")
        self.assertEqual(cmd[cmd.index("--steps") + 1], "50")
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "4.0")
        self.assertNotIn("--lora", cmd)
        # Default size handling is unchanged from Qwen generate.
        self.assertEqual(cmd[cmd.index("--width") + 1], "1328")
        self.assertEqual(cmd[cmd.index("--height") + 1], "1328")
        self.assertEqual(cmd[cmd.index("--seed") + 1], "42")

    def test_generate_zimage_turbo(self):
        run = self._run(cli.run_generate, self._opts(turbo=True))
        self.assertEqual(run.call_count, 1)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-z-image-turbo")
        self.assertEqual(cmd[cmd.index("--model") + 1],
                         "Tongyi-MAI/Z-Image-Turbo")
        self.assertEqual(cmd[cmd.index("--base-model") + 1], "z-image-turbo")
        self.assertEqual(cmd[cmd.index("--steps") + 1], "9")
        # Minimum guidance: turbo is guidance-distilled, not guidance 1.0.
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "0.0")
        # Turbo is a different model here, not the Qwen Lightning LoRA.
        self.assertNotIn("--lora", cmd)

    def test_generate_zimage_respects_device_preset(self):
        run = self._run(cli.run_generate, self._opts(device="phone"))
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--width") + 1], "928")
        self.assertEqual(cmd[cmd.index("--height") + 1], "1664")
        self.assertEqual(cmd[cmd.index("--model") + 1], "Tongyi-MAI/Z-Image")

    def test_generate_without_zimage_keeps_qwen(self):
        run = self._run(cli.run_generate, self._opts(z_image=False))
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-qwen")
        self.assertEqual(cmd[cmd.index("--model") + 1],
                         "mflux-community/qwen-image-2512-mflux-bf16")
        self.assertEqual(cmd[cmd.index("--steps") + 1], "50")

    def test_main_dispatches_zimage_turbo(self):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.main(["--mode", "generate", "--prompt", "a fox",
                          "--output", self.output_base, "--seed", "42",
                          "--zImage", "--turbo"])
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-z-image-turbo")
        self.assertEqual(cmd[cmd.index("--steps") + 1], "9")
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "0.0")

    def test_expand_rejects_zimage_without_running(self):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
                cli.run_expand(self._opts(mode="expand", device="phone",
                                          image_paths=self.input_path,
                                          num_images="1"))
        self.assertEqual(ctx.exception.code, 1)
        run.assert_not_called()

    def test_style_rejects_zimage(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_style(self._opts(mode="style", style="pixar"))

    def test_style_json_rejects_zimage(self):
        path = os.path.join(self.tmp.name, "style.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(JSON_STYLE)
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_style_json(self._opts(mode="style-json", style_file=path))

    def test_upscale_rejects_zimage(self):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
                cli.run_upscale(self._opts(mode="upscale",
                                           image_path=self.input_path))
        self.assertEqual(ctx.exception.code, 1)
        run.assert_not_called()


class TestStyleRejectedElsewhere(unittest.TestCase):
    def _opts(self, **overrides):
        opts = {
            "mode": "", "prompt": "a fox", "file": "", "device": "",
            "image_paths": "", "image_path": "", "output": "out",
            "seed": "", "num_images": "", "style": "pixar",
            "resolution": "2x",
        }
        opts.update(overrides)
        return opts

    def test_generate_rejects_style(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_generate(self._opts(mode="generate"))

    def test_expand_rejects_style(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_expand(self._opts(mode="expand", device="ipad"))

    def test_upscale_rejects_style(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_upscale(self._opts(mode="upscale", image_path="x.png"))

    def test_generate_rejects_style_file(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_generate(self._opts(mode="generate", style="", style_file="s.md"))


if __name__ == "__main__":
    unittest.main()
