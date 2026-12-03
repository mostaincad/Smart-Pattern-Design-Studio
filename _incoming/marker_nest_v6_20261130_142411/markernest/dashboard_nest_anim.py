"""Natural green bird carrying twig/grass and progressively weaving a nest inside the blue dashboard panel."""
import math
import time

def draw_dashboard_bird_nest(canvas, split_x, gh, progress_frac, efficiency_pct, running=True):
    """Render natural green bird with twig in beak + leafy branch + 6-stage progressive nest inside blue panel."""
    cx = (split_x - 8.0) * 0.54
    cy = gh * 0.64
    prog = max(0.0, min(1.0, float(progress_frac)))
    t = time.time()
    bob = math.sin(t * 6.5) * 1.5 if running else 0.0
    head_nod = math.sin(t * 9.0) * 1.1 if running else 0.0

    # 1. Natural supporting branch & small green leaves (present from 0% to 100%)
    canvas.create_line(cx - 58, cy + 12, cx - 10, cy + 9, cx + 48, cy + 11, cx + 68, cy + 7,
                       fill="#7c4d25", width=3.2, smooth=True)
    canvas.create_line(cx + 22, cy + 10, cx + 42, cy + 3, fill="#6b3f1d", width=2.0)

    # Small green leaves on branch
    leaves = [
        (cx - 50, cy + 10, cx - 60, cy + 4, cx - 45, cy + 6),
        (cx + 44, cy + 3, cx + 54, cy - 2, cx + 48, cy + 7),
        (cx + 62, cy + 8, cx + 72, cy + 3, cx + 65, cy + 11),
    ]
    for lx1, ly1, lx2, ly2, lx3, ly3 in leaves:
        canvas.create_polygon(lx1, ly1, lx2, ly2, lx3, ly3, fill="#4caf50", outline="#2e7d32", smooth=True)

    # 2. Progressive 6-Stage Nest Construction (driven strictly by real nesting progress!)
    if prog > 0.01:
        # Scale nest width & wall height smoothly with real progress (0% -> 100%)
        rx = 16.0 + 22.0 * min(1.0, prog * 1.25)
        ry = 5.0 + 8.5 * prog
        twig_palette = ("#c68642", "#e0a96d", "#9e6229", "#f2c97d", "#b57638")

        # Outer & base twigs (1-25% -> 100%)
        max_twigs = 30
        num_twigs = max(3, int(round(max_twigs * prog)))
        for i in range(num_twigs):
            frac_i = i / float(max_twigs)
            ang = math.pi * (0.06 + 0.88 * ((i * 7) % max_twigs) / float(max_twigs))
            layer_y = (i % 4) * 2.1 * prog
            x1 = cx - rx * math.cos(ang) - 4.0
            y1 = cy + ry * 0.45 * math.sin(ang) - layer_y + 4.0
            x2 = cx + rx * math.cos(ang * 0.9) + 4.0
            y2 = cy + ry * 0.55 * math.sin(ang * 1.1) - layer_y * 0.7 + 3.0
            canvas.create_line(x1, y1, x2, y2, fill=twig_palette.__getitem__(i % 5), width=1.5)

        # Mid-to-Advanced woven bowl wall (25% -> 100%)
        if prog >= 0.25:
            canvas.create_arc(
                cx - rx + 2, cy - ry + 1, cx + rx - 2, cy + ry + 5,
                start=185, extent=170, style="arc", outline="#d49a5a", width=2.4
            )
        # Advanced-to-Late golden dry grass lining & inner bowl (50% -> 100%)
        if prog >= 0.50:
            canvas.create_arc(
                cx - rx + 6, cy - ry + 3, cx + rx - 6, cy + ry + 2,
                start=190, extent=160, style="arc", outline="#f7dc88", width=1.8
            )
            # Fine grass fibers sticking slightly out of rim
            canvas.create_line(cx - rx + 3, cy + 1, cx - rx - 5, cy - 3, fill="#f7dc88", width=1.1)
            canvas.create_line(cx + rx - 3, cy + 1, cx + rx + 5, cy - 3, fill="#f7dc88", width=1.1)

        # Late-to-Complete soft inner cup (75% -> 100%)
        if prog >= 0.75:
            canvas.create_oval(
                cx - rx * 0.55, cy - 2.0, cx + rx * 0.55, cy + 3.5,
                fill="#8d5524", outline="#e6b87d", width=1.2
            )

    # 3. Natural Green Bird perched on right side of branch/nest, holding twig & dry grass in beak
    bx = (cx + 26.0) if running else (cx + 32.0)
    by = (cy - 6.0 + bob) if running else (cy + 1.0)

    # Tail feathers (angled downward-right)
    canvas.create_polygon(
        bx + 7, by + 1,
        bx + 18, by + 6,
        bx + 16, by + 9,
        bx + 6, by + 4,
        fill="#2e7d32", outline="#1b5e20"
    )

    # Plump natural green bird body
    canvas.create_oval(bx - 8, by - 5, bx + 9, by + 6, fill="#4caf50", outline="#1b5e20", width=1.1)
    # Soft yellow-green chest highlight
    canvas.create_arc(bx - 7, by - 3, bx + 4, by + 5, start=140, extent=130, style="chord", fill="#aed581", outline="")

    # Animated wing (subtle flutter while weaving, folded when resting at 100%)
    wing_lift = (-4.5 if int(t * 8) % 2 == 0 else -1.0) if running else 0.5
    canvas.create_polygon(
        bx - 2, by - 2,
        bx + 6, by + wing_lift - 3,
        bx + 8, by + 2,
        bx, by + 3,
        fill="#388e3c", outline="#1b5e20"
    )

    # Bird head (facing left toward the nest)
    hx = bx - 8.5
    hy = by - 5.5 + head_nod
    canvas.create_oval(hx - 5.5, hy - 5.0, hx + 5.0, hy + 4.5, fill="#66bb6a", outline="#1b5e20", width=1.1)

    # Eye (with occasional blink)
    blinking = running and (int(t * 3.0) % 11 == 0)
    if blinking:
        canvas.create_line(hx - 3.0, hy - 1.0, hx - 0.5, hy - 1.0, fill="#111111", width=1.2)
    else:
        canvas.create_oval(hx - 3.2, hy - 2.2, hx - 0.6, hy + 0.4, fill="#111111", outline="")
        canvas.create_oval(hx - 2.6, hy - 1.8, hx - 1.8, hy - 1.0, fill="white", outline="")

    # Pointed beak facing left
    beak_x = hx - 5.2
    beak_y = hy + 0.2
    canvas.create_polygon(
        beak_x, beak_y - 1.8,
        beak_x - 5.5, beak_y,
        beak_x, beak_y + 1.8,
        fill="#ffb703", outline="#b87d00"
    )

    # Twig & golden grass held firmly inside the bird's beak while building (< 100%)
    if running or prog < 0.99:
        tip_x = beak_x - 3.2
        tip_y = beak_y + 0.2
        # Main brown twig held across the beak
        canvas.create_line(tip_x - 11.0, tip_y + 4.5, tip_x + 7.0, tip_y - 3.5, fill="#e0a96d", width=1.8)
        # Fine golden grass blade held alongside twig
        canvas.create_line(tip_x - 9.0, tip_y + 2.0, tip_x + 8.0, tip_y - 1.0, fill="#ffe066", width=1.2)
        # Tiny green sprout leaf on twig tip
        canvas.create_oval(tip_x - 12.5, tip_y + 3.0, tip_x - 9.5, tip_y + 5.5, fill="#81c784", outline="")
