# Image-generation prompt — paste into Gemini after it has seen the brand sheet

Use this after the review, so it generates in the direction it just argued for.
Gemini's image output is a raster, so treat the result as a **concept to react to**,
not a file to ship. Precise icon geometry comes from `build_brand.py`.

---

Generate four distinct variations of an app icon, all following the same art direction.

**Subject:** a tool that turns an Instagram Reel or TikTok into a transcript. The icon must show the transformation of *spoken word into written text* in a single continuous mark — audio going in on the left, text coming out on the right, with one element visually carrying the turn between them.

**Composition, per variation:** a single rounded speech bubble. Inside it, vertical audio bars on the left progressively become horizontal text lines on the right. Vary how the transition is handled: a diagonal bridging element in one; bars lengthening into rules in another; a fold or bend in a third; an unbroken band that changes direction in the fourth.

**Art direction:**
- Flat vector icon. Hard edges, geometric construction, no gradients, no drop shadows, no bevels, no 3D, no photorealism.
- Two colours only: a deep signal red (#D9342A) and white. Nothing else.
- Bold and simple enough to read at 16 px. Fewer elements, thicker strokes.
- Even margins; the mark optically centred in a square canvas.
- Plain flat background, no texture, no grid, no mockup, no phone, no desktop.
- No text, no letters, no numbers anywhere in the image.

**Output:** four square images, arranged in a 2×2 grid on one sheet, each labelled with a small number. Below each, state in one line what that variation's transition idea is.
