# Making and rigging the animal with Meshy

Any generator and any rigger will do. These notes are for the [Meshy API](https://docs.meshy.ai/en/api/v2/rigging), v2, read in December 2026. Check the current pages before you rely on a detail. Put the key in the environment variable `MESHY_API_KEY`; never print it or write it to a file.

1. **Start from a correct picture.** Shape comes from the picture, so use a square side or three-quarter view of an animal with the right proportions, standing on four separate feet, legs not overlapping. Have the rights to the picture.
2. **Make the model.** `POST https://api.meshy.ai/openapi/v2/image-to-3d` with `image_url` and `texture_model`.
3. **Check before you pay for rigging.** Run `form`, then `orient`. Too far off for `reshape` (more than about 25 percent)? Generate again from a better picture.
4. **Rig it.** `POST https://api.meshy.ai/openapi/v2/rigging` with `"animation_type": "quadruped"` and `model_url` (a GLB; a data URI works for files up to 100 MB). The model must face +Z in glTF, which is what `orient` writes, and have at most 380,000 triangles. A model facing another way can get a wrong skeleton even when the task succeeds.
5. **Wait and download.** Every create call returns a task `id`. Poll `GET https://api.meshy.ai/openapi/v2/tasks/{id}` until `status` is `SUCCEEDED`, waiting as long as `Retry-After` says. The rigged file is `output.rigged_character_glb_url`. Links stop working at `expires_at`, so download at once.

Then go on with `detect`. Bone names sit one joint off from anatomy in places, and names can differ between left and right. That is fine: `detect` goes by position.

Automatic skinning ties much of the belly to the legs. `skin` moves it to the spine. It is measured again by `check` (`belly`).

Version 1 of the API stops on 15 March 2027.
