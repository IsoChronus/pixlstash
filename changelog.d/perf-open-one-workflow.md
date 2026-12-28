- Fixed: opening one workflow on a large library took as long as reading the
  whole Workflows screen. PixlStash now looks up covers and models for the
  opened workflow only.
- Fixed: the Workflows screen was read again in the background after every
  import or ComfyUI run, even while it was closed. It is now read when you open
  it.
