import os, glob
from PIL import Image
OUT = r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\output_transparent\click_action"
files = sorted(glob.glob(os.path.join(OUT, "frame_*.png")))
print("n frames:", len(files))
idxs = [0, 15, 30, 45, 60, 75, 90, 105, 120, 149]
tiles = []
for i in idxs:
    im = Image.open(files[i]).convert("RGBA")
    tiles.append(im)
cols, rows = 5, 2
tw, th = 200, 133
sheet = Image.new("RGBA", (cols*tw, rows*th), (0,0,0,0))
for k,im in enumerate(tiles):
    r,c = divmod(k, cols)
    im2 = im.resize((tw,th), Image.LANCZOS)
    sheet.alpha_composite(im2, (c*tw, r*th))
os.makedirs(r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\click", exist_ok=True)
sheet.save(r"C:\Users\Thinkpad\WorkBuddy\2026-08-13-12-44-37\_diagnose\click\montage.png")
print("saved montage")
