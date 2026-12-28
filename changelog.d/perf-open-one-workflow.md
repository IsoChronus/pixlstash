- Fixed: opening one workflow on a large library took as long as reading the
  whole Workflows screen. PixlStash now looks up covers and models for the
  opened workflow only.
- Fixed: once you had opened the Workflows screen, PixlStash read it again in
  the background whenever an import or a ComfyUI run changed a workflow, even
  after you had left it. It is now read when you come back.
