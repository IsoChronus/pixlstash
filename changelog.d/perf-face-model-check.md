- Changed: PixlStash reads far less from the disk to check for faces made with
  an older face model. This matters most for a large library on a slow disk. The
  library gets one new index at the first start after the update.
