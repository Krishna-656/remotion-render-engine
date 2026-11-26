import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orchestrator.dynamic_scenes import (
    STUB_INDEX_TS,
    apply_dynamic_scenes,
    is_dynamic_scenes_enabled,
    reset_generated_scenes,
    sanitize_tsx_code,
    select_dynamic_scene_indices,
)


VALID_SCENE_TSX = """import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {SceneComponentProps} from '../types';

export const Scene_1: React.FC<SceneComponentProps> = ({palette, portrait}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const s = spring({frame, fps});
  const op = interpolate(frame, [0, 20], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{opacity: op, transform: `scale(${s})`}}>
      <div style={{color: palette[0] ?? '#fff'}}>{portrait ? '9:16' : '16:9'}</div>
    </AbsoluteFill>
  );
};
"""


class DynamicScenesTests(unittest.TestCase):
    def test_kill_switch_respects_env_var(self) -> None:
        with patch.dict(os.environ, {"DYNAMIC_REMOTION_SCENES": "1"}):
            self.assertTrue(is_dynamic_scenes_enabled())
        with patch.dict(os.environ, {"DYNAMIC_REMOTION_SCENES": "0"}):
            self.assertFalse(is_dynamic_scenes_enabled())
        with patch.dict(os.environ, {"DYNAMIC_REMOTION_SCENES": "false"}):
            self.assertFalse(is_dynamic_scenes_enabled())

    def test_select_indices_prioritizes_repeating_templates_and_skips_hook(self) -> None:
        scenes = [
            {"sceneType": "hook"},
            {"sceneType": "visual"},
            {"sceneType": "3d-hologram"},
            {"sceneType": "stat"},
            {"sceneType": "isometric-circuit"},
            {"sceneType": "neural-synapse"},
            {"sceneType": "comparison"},
        ]
        chosen = select_dynamic_scene_indices(scenes, max_scenes=3)
        self.assertEqual(chosen, [2, 4, 5])
        self.assertNotIn(0, chosen)

    def test_sanitize_tsx_code_strips_fences_and_blocks_unsafe_code(self) -> None:
        fenced = f"```tsx\n{VALID_SCENE_TSX}\n```"
        cleaned = sanitize_tsx_code(fenced, "Scene_1")
        self.assertIsNotNone(cleaned)
        self.assertTrue(cleaned.startswith("import React from 'react';"))

        bad_import = VALID_SCENE_TSX.replace("'remotion'", "'lucide-react'")
        self.assertIsNone(sanitize_tsx_code(bad_import, "Scene_1"))

        bad_eval = VALID_SCENE_TSX + "\neval('1+1');\n"
        self.assertIsNone(sanitize_tsx_code(bad_eval, "Scene_1"))

        wrong_export = VALID_SCENE_TSX.replace("Scene_1", "Scene_99")
        self.assertIsNone(sanitize_tsx_code(wrong_export, "Scene_1"))

    def test_apply_dynamic_scenes_upgrades_when_tsc_passes_and_falls_back_on_tsc_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project_dir = Path(tmp)
            scenes = [
                {"sceneType": "hook", "title": "Hook"},
                {"sceneType": "3d-hologram", "title": "Chip", "visualData": {"modelType": "microchip"}},
                {"sceneType": "visual", "title": "B-Roll", "visualData": {"imageQuery": "city"}},
            ]

            class FakeResp:
                ok = True
                def json(self):
                    return {
                        "candidates": [{
                            "content": {
                                "parts": [{
                                    "text": json.dumps({
                                        "scenes": [{"componentId": "Scene_1", "code": VALID_SCENE_TSX}]
                                    })
                                }]
                            }
                        }]
                    }

            with (
                patch.dict(os.environ, {"DYNAMIC_REMOTION_SCENES": "1"}),
                patch("orchestrator.dynamic_scenes.requests.post", return_value=FakeResp()),
                patch("orchestrator.dynamic_scenes.run_typecheck", return_value=(True, "")),
            ):
                upgraded = apply_dynamic_scenes(
                    scenes,
                    topic="How Spotify Works",
                    visual_style="cyber",
                    project_dir=project_dir,
                    api_keys=["fake-key"],
                )

            self.assertEqual(upgraded, [1])
            self.assertEqual(scenes[1]["sceneType"], "dynamic")
            self.assertEqual(scenes[1]["visualData"]["componentId"], "Scene_1")
            self.assertTrue((project_dir / "src" / "components" / "generated" / "Scene_1.tsx").is_file())

            # Now simulate tsc failure -> must reset stub and leave original sceneType intact
            scenes_fail = [
                {"sceneType": "hook", "title": "Hook"},
                {"sceneType": "3d-hologram", "title": "Chip", "visualData": {"modelType": "microchip"}},
            ]
            with (
                patch.dict(os.environ, {"DYNAMIC_REMOTION_SCENES": "1"}),
                patch("orchestrator.dynamic_scenes.requests.post", return_value=FakeResp()),
                patch("orchestrator.dynamic_scenes.run_typecheck", return_value=(False, "TS2322 error")),
            ):
                upgraded_fail = apply_dynamic_scenes(
                    scenes_fail,
                    topic="How Spotify Works",
                    visual_style="cyber",
                    project_dir=project_dir,
                    api_keys=["fake-key"],
                )

            self.assertEqual(upgraded_fail, [])
            self.assertEqual(scenes_fail[1]["sceneType"], "3d-hologram")
            self.assertFalse((project_dir / "src" / "components" / "generated" / "Scene_1.tsx").exists())
            self.assertEqual(
                (project_dir / "src" / "components" / "generated" / "index.ts").read_text(encoding="utf-8"),
                STUB_INDEX_TS,
            )


if __name__ == "__main__":
    unittest.main()
