# Making and rigging the animal with Meshy

Any generator and any rigger will do. These notes are for the [Meshy API](https://docs.meshy.ai/en/api/v2/rigging), v2, read in December 2026. Check the current pages before you rely on a detail. Put the key in the environment variable `MESHY_API_KEY`; never print it or write it to a file.

1. **Start from a correct picture.** Shape comes from the picture, so use a square side or three-quarter view of an animal with the right proportions, standing on four separate feet, legs not overlapping. Have the rights to the picture.
2. **Make the model.** `POST https://api.meshy.ai/openapi/v2/image-to-3d` with `image_url` and `texture_model`.
3. **Check before you pay for rigging.** Run `form`, then `orient`. Too far off for `reshape` (more than about 25 percent)? Generate again from a better picture.
4. **Rig it.** `POST https://api.meshy.ai/openapi/v2/rigging` with `"animation_type": "quadruped"` and `model_url` (a GLB; a data URI works for files up to 100 MB). The model must face +Z in glTF, which is what `orient` writes, and have at most 380,000 triangles. A model facing another way can get a wrong skeleton even when the task succeeds.
   Is the model still a Meshy task (`input_task_id`, not a file of your own)? Then the [rigging check](https://docs.meshy.ai/en/api/v2/rigging-check), `POST https://api.meshy.ai/openapi/v2/rigging/check`, says beforehand whether it can be rigged and as what. It looks at the preview picture of the task, so step 3 is still needed.
5. **Wait and download.** Every create call returns a task `id`. Poll `GET https://api.meshy.ai/openapi/v2/tasks/{id}` until `status` is `SUCCEEDED`, waiting as long as `Retry-After` says. The rigged file is `output.rigged_character_glb_url`. Links stop working at `expires_at`, so download at once.

Then go on with `detect`. Bone names sit one joint off from anatomy in places, and names can differ between left and right. That is fine: `detect` goes by position. If a leg has too few joints for this animal, or `form --map` says that a joint sits too low, run `mend` ([bone-map.md](bone-map.md)).

Automatic skinning can tie part of the belly to the legs. `skin` moves it to the spine, and `check` measures it again (`belly`).

## A clip from the library, or one built here?

The API also has ready-made clips for four-legged rigs ([docs](https://docs.meshy.ai/en/api/v2/animation)). A rigging task usually brings a walk and a run (`output.basic_animations`). `GET https://api.meshy.ai/openapi/v2/animations/library` lists the rest; use those with `rig_type` `quadruped`.

- **Library first** when you want something this skill does not build (an attack, eating, a mood), a quick preview, or a background animal.
- **Build here** when the player controls the animal: you get matching start, stop, turn and gait changes, and a speed at which the feet stand still.
- **Mixing is fine.** Check a library clip like any other: `detect` the file, then `check FILE --species SPECIES --map W/map.json --as CLIP_NAME=walk`. A clip made for another build can break a joint limit; play it slower, choose another one, or build that one here.

Version 1 of the API stops on 15 March 2027.
