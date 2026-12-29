- Fixed: undoing a large move of pictures between folders is much faster when
  PixlStash keeps a prepared copy beside many of them. It makes such a copy when
  a rotated PNG is opened at full size, or when somebody opens a picture in a
  set, person or project that is shared with a watermark. The undo went through
  the whole library once for each of these pictures. It now does so once for a
  hundred of them.
- Fixed: the folder layout dialog shows sooner how many pictures would move. It
  now checks where a folder leads once for each group of pictures, not once for
  every picture.
