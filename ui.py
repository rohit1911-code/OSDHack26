import os, json, time, math, random, threading
import tkinter as tk
from collections import deque
from PIL import Image, ImageTk, ImageDraw
import sys
from pathlib import Path


def get_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


BASE_DIR   = get_base_dir()
CONFIG_DIR = BASE_DIR / "config"
API_FILE   = CONFIG_DIR / "api_keys.json"

SYSTEM_NAME = "J.A.R.V.I.S"
MODEL_BADGE = "MARK XXX"

C_BG     = "#000000"
C_PRI    = "#00d4ff"
C_MID    = "#007a99"
C_DIM    = "#003344"
C_PANEL  = "#01080d"
C_TEXT   = "#e0f7fa"
C_DIMMER = "#001520"
C_DIMMER = "#001520"
C_ACC    = "#ff6600"
C_ACC2   = "#ffcc00"
C_TEXT   = "#8ffcff"
C_PANEL  = "#010c10"
C_GREEN  = "#00ff88"
C_RED    = "#ff3333"

import colorsys
def get_dynamic_color(hue_offset, saturation=1.0, value=1.0, alpha=255):
    h = (hue_offset % 360) / 360.0
    r, g, b = colorsys.hsv_to_rgb(h, saturation, value)
    f = alpha / 255.0
    return f"#{int(r*255*f):02x}{int(g*255*f):02x}{int(b*255*f):02x}"


class VolumeSlider(tk.Canvas):
    def __init__(self, parent, width=150, height=30, command=None, *args, **kwargs):
        super().__init__(parent, width=width, height=height, bg=C_PANEL, highlightthickness=0, *args, **kwargs)
        self.w = width
        self.h = height
        self.command = command
        self.value = 1.0 # 0.0 to 1.0
        
        self.bind("<Button-1>", self.on_click)
        self.bind("<B1-Motion>", self.on_drag)
        self.draw()

    def draw(self):
        self.delete("all")
        cy = self.h // 2 + 5
        pad_x = 10
        usable_w = self.w - 2 * pad_x
        
        # Base track
        self.create_line(pad_x, cy, self.w - pad_x, cy, fill=C_DIM, width=6, capstyle=tk.ROUND)
        
        # Active track
        act_x = pad_x + int(usable_w * self.value)
        if act_x > pad_x:
            self.create_line(pad_x, cy, act_x, cy, fill=C_PRI, width=6, capstyle=tk.ROUND)
        
        # Thumb
        self.create_oval(act_x - 7, cy - 7, act_x + 7, cy + 7, fill=C_DIMMER, outline=C_ACC, width=2)
        
        # Text label
        self.create_text(pad_x, 10, text=f"SPEAKER: {int(self.value*100)}%", fill=C_TEXT, font=("Courier", 9, "bold"), anchor="w")

    def _update_val(self, x):
        pad_x = 10
        usable_w = self.w - 2 * pad_x
        val = (x - pad_x) / usable_w
        self.value = max(0.0, min(1.0, val))
        self.draw()
        if self.command:
            self.command(self.value)

    def on_click(self, event):
        self._update_val(event.x)

    def on_drag(self, event):
        self._update_val(event.x)


class JarvisUI:
    def __init__(self, face_path, size=None):
        self.root = tk.Tk()
        self.root.title("J.A.R.V.I.S — MARK XXX")
        self.root.resizable(False, False)

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        W  = min(sw, 984)
        H  = min(sh, 816)
        self.root.geometry(f"{W}x{H}+{(sw-W)//2}+{(sh-H)//2}")
        self.root.configure(bg=C_BG)

        self.W = W
        self.H = H

        self.FACE_SZ = min(int(H * 0.54), 400)
        self.FCX     = W // 2
        self.FCY     = int(H * 0.13) + self.FACE_SZ // 2

        self.speaking     = False
        self.scale        = 1.0
        self.target_scale = 1.0
        self.halo_a       = 60.0
        self.target_halo  = 60.0
        self.last_t       = time.time()
        self.tick         = 0
        self.scan_angle   = 0.0
        self.scan2_angle  = 180.0
        self.rings_spin   = [0.0, 120.0, 240.0]
        self.tilt_x       = 0.0
        self.tilt_y       = 0.0
        self.hue_base     = 180.0 # base cyan/blue
        self.pulse_r      = [0.0, self.FACE_SZ * 0.26, self.FACE_SZ * 0.52]
        self.status_text  = "INITIALISING"
        self.status_blink = True
        
        self.mic_muted      = False
        self.speaker_volume = 1.0

        self.typing_queue = deque()
        self.is_typing    = False
        self.on_command_callback = None

        self._face_pil         = None
        self._has_face         = False
        self._face_scale_cache = None
        self._load_face(face_path)

        self.bg = tk.Canvas(self.root, width=W, height=H,
                            bg=C_BG, highlightthickness=0)
        self.bg.place(x=0, y=0)

        LW = int(W * 0.72)
        LH = 138
        self.log_frame = tk.Frame(self.root, bg=C_PANEL,
                                  highlightbackground=C_MID,
                                  highlightthickness=1)
        self.log_frame.place(x=(W - LW) // 2, y=H - LH - 70, width=LW, height=LH)  # Shifted up to make room for input
        self.log_text = tk.Text(self.log_frame, fg=C_TEXT, bg=C_PANEL,
                                insertbackground=C_TEXT, borderwidth=0,
                                wrap="word", font=("Courier", 10), padx=10, pady=6)
        self.log_text.pack(fill="both", expand=True)
        self.log_text.configure(state="disabled")
        self.log_text.tag_config("you", foreground="#e8e8e8")
        self.log_text.tag_config("ai",  foreground=C_PRI)
        self.log_text.tag_config("sys", foreground=C_ACC2)
        
        # Add Input Field Frame
        self.input_frame = tk.Frame(self.root, bg=C_PANEL,
                                    highlightbackground=C_MID,
                                    highlightthickness=1)
        self.input_frame.place(x=(W - LW) // 2, y=H - 60, width=LW, height=32)
        
        self.command_entry = tk.Entry(self.input_frame, fg=C_TEXT, bg=C_PANEL,
                                      insertbackground=C_TEXT, borderwidth=0, font=("Courier", 10))
        self.command_entry.pack(fill="both", expand=True, padx=10, pady=6)
        self.command_entry.bind("<Return>", self._handle_command_input)

        # Add Agent Reset Button (Right side)
        TW = 220
        self.reset_frame = tk.Frame(self.root, bg=C_PANEL,
                                   highlightbackground=C_DIM,
                                   highlightthickness=1)
        self.reset_frame.place(x=W - TW - 20, y=90, width=TW, height=60)
        
        self.reset_button = tk.Button(self.reset_frame, text="RESTART AGENT", fg=C_PRI, bg=C_PANEL,
                                     activebackground=C_DIM, activeforeground=C_TEXT,
                                     font=("Courier", 11, "bold"), borderwidth=0, cursor="hand2",
                                     command=self._handle_reconnect)
        self.reset_button.pack(fill="both", expand=True, padx=2, pady=2)
        
        self.on_reconnect_callback = None

        # Add Audio Controls Frame (Right middle)
        self.audio_frame = tk.Frame(self.root, bg=C_PANEL,
                                    highlightbackground=C_DIM,
                                    highlightthickness=1)
        self.audio_frame.place(x=W - TW - 20, y=(H - 140) // 2, width=TW, height=140)
        
        tk.Label(self.audio_frame, text="AUDIO SYSTEM", fg=C_ACC2, bg=C_PANEL, 
                 font=("Courier", 10, "bold")).pack(pady=(5, 5))
        tk.Frame(self.audio_frame, bg=C_DIM, height=1).pack(fill="x", padx=10, pady=(0, 5))
        
        controls_inner = tk.Frame(self.audio_frame, bg=C_PANEL)
        controls_inner.pack(fill="both", expand=True, padx=5, pady=2)
        
        self.mute_btn = tk.Button(controls_inner, text="MIC: ON", fg=C_GREEN, bg=C_PANEL,
                                  activebackground=C_DIM, activeforeground=C_TEXT,
                                  font=("Courier", 9, "bold"), borderwidth=1, cursor="hand2",
                                  command=self._toggle_mute)
        self.mute_btn.pack(side="top", pady=(5, 5), fill="x", padx=20)

        self.vol_slider = VolumeSlider(controls_inner, width=190, height=45, command=self._set_volume)
        self.vol_slider.pack(side="top", pady=(0, 5))

        # Add Reminders Bar (Left side)
        RW = 280
        TH = int(H * 0.6)
        self.reminder_frame = tk.Frame(self.root, bg=C_PANEL,
                                       highlightbackground=C_DIM,
                                       highlightthickness=1)
        self.reminder_frame.place(x=20, y=90, width=RW, height=TH)

        tk.Label(self.reminder_frame, text="REMINDERS", fg=C_ACC2, bg=C_PANEL, 
                 font=("Courier", 11, "bold")).pack(pady=(10, 5))
        
        # Line separator
        tk.Frame(self.reminder_frame, bg=C_DIM, height=1).pack(fill="x", padx=10, pady=(0, 10))
        
        self.reminder_listbox = tk.Listbox(self.reminder_frame, bg=C_PANEL, fg=C_TEXT,
                                           selectbackground=C_DIM, selectforeground=C_TEXT,
                                           borderwidth=0, highlightthickness=0,
                                           font=("Courier", 9))
        self.reminder_listbox.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._api_key_ready = self._api_keys_exist()
        self._agent_started = False
        
        if not self._api_key_ready:
            self._show_setup_ui()
        else:
            self._show_start_ui()

        self._animate()
        self.root.protocol("WM_DELETE_WINDOW", lambda: os._exit(0))

    def _load_face(self, path):
        FW = self.FACE_SZ
        try:
            img  = Image.open(path).convert("RGBA").resize((FW, FW), Image.LANCZOS)
            mask = Image.new("L", (FW, FW), 0)
            ImageDraw.Draw(mask).ellipse((2, 2, FW - 2, FW - 2), fill=255)
            img.putalpha(mask)
            self._face_pil = img
            self._has_face = True
        except Exception:
            self._has_face = False

    @staticmethod
    def _ac(r, g, b, a):
        f = a / 255.0
        return f"#{int(r*f):02x}{int(g*f):02x}{int(b*f):02x}"

    def _animate(self):
        self.tick += 1
        t   = self.tick
        now = time.time()

        if now - self.last_t > (0.14 if self.speaking else 0.55):
            if self.speaking:
                self.target_scale = random.uniform(1.05, 1.11)
                self.target_halo  = random.uniform(138, 182)
            else:
                self.target_scale = random.uniform(1.001, 1.007)
                self.target_halo  = random.uniform(50, 68)
            self.last_t = now
            
        # Smooth color and tilt transitions
        self.hue_base = (self.hue_base + 0.2) % 360
        tx_target = math.sin(t * 0.02) * 15.0 if not self.speaking else random.uniform(-25, 25)
        ty_target = math.cos(t * 0.015) * 10.0 if not self.speaking else random.uniform(-15, 15)
        self.tilt_x += (tx_target - self.tilt_x) * 0.1
        self.tilt_y += (ty_target - self.tilt_y) * 0.1

        sp = 0.35 if self.speaking else 0.16
        self.scale  += (self.target_scale - self.scale) * sp
        self.halo_a += (self.target_halo  - self.halo_a) * sp

        for i, spd in enumerate([1.2, -0.8, 1.9] if self.speaking else [0.5, -0.3, 0.82]):
            self.rings_spin[i] = (self.rings_spin[i] + spd) % 360

        self.scan_angle  = (self.scan_angle  + (2.8 if self.speaking else 1.2)) % 360
        self.scan2_angle = (self.scan2_angle + (-1.7 if self.speaking else -0.68)) % 360

        pspd  = 3.8 if self.speaking else 1.8
        limit = self.FACE_SZ * 0.72
        new_p = [r + pspd for r in self.pulse_r if r + pspd < limit]
        if len(new_p) < 3 and random.random() < (0.06 if self.speaking else 0.022):
            new_p.append(0.0)
        self.pulse_r = new_p

        if t % 40 == 0:
            self.status_blink = not self.status_blink

        self._draw()
        self.root.after(16, self._animate)

    def _project_3d(self, x, y, z, fov=400):
        # Apply slight 3D rotation based on tilt_x and tilt_y
        rad_x = math.radians(self.tilt_y) 
        rad_y = math.radians(self.tilt_x)
        
        # Center coordinates
        cx, cy = x - self.FCX, y - self.FCY
        
        # Rotate Y
        x1 = cx * math.cos(rad_y) - z * math.sin(rad_y)
        z1 = cx * math.sin(rad_y) + z * math.cos(rad_y)
        
        # Rotate X
        y2 = cy * math.cos(rad_x) - z1 * math.sin(rad_x)
        z2 = cy * math.sin(rad_x) + z1 * math.cos(rad_x)
        
        # Project
        z_adj = z2 + fov
        if z_adj <= 0: z_adj = 0.1
        factor = fov / z_adj
        
        px = x1 * factor + self.FCX
        py = y2 * factor + self.FCY
        
        return px, py
        
    def _draw(self):
        c    = self.bg
        W, H = self.W, self.H
        t    = self.tick
        FCX  = self.FCX
        FCY  = self.FCY
        FW   = self.FACE_SZ
        c.delete("all")

        # Dynamic primary and dim colors based on sine wave hue shifting
        hue_p = self.hue_base
        hue_a = (self.hue_base + 30) % 360  # accent hue
        c_pri_solid = get_dynamic_color(hue_p, 0.8, 1.0, 255)
        c_mid_solid = get_dynamic_color(hue_p, 0.6, 0.8, 255)
        c_dim_solid = get_dynamic_color(hue_p, 0.7, 0.4, 255)
        c_acc_solid = get_dynamic_color(hue_a, 0.9, 1.0, 255)

        # Draw grid background
        for x in range(0, W, 44):
            for y in range(0, H, 44):
                c.create_rectangle(x, y, x+1, y+1, fill=C_DIMMER, outline="")

        # Depth 1: Outer Halos
        for r in range(int(FW * 0.54), int(FW * 0.28), -22):
            frac = 1.0 - (r - FW * 0.28) / (FW * 0.26)
            ga   = max(0, min(255, int(self.halo_a * 0.09 * frac)))
            
            # Simple 3D oval approximation
            pts = []
            for angle in range(0, 360, 15):
                rad = math.radians(angle)
                px, py = self._project_3d(FCX + r * math.cos(rad), FCY + r * math.sin(rad), -20)
                pts.extend([px, py])
            c.create_polygon(pts, outline=get_dynamic_color(hue_p, 1.0, 1.0, ga), fill="", width=2, smooth=True)

        # Depth 2: Expanding Pulses
        for pr in self.pulse_r:
            pa = max(0, int(220 * (1.0 - pr / (FW * 0.72))))
            r  = int(pr)
            pts = []
            for angle in range(0, 360, 15):
                rad = math.radians(angle)
                px, py = self._project_3d(FCX + r * math.cos(rad), FCY + r * math.sin(rad), -10)
                pts.extend([px, py])
            c.create_polygon(pts, outline=get_dynamic_color(hue_p, 0.8, 1.0, pa), fill="", width=2, smooth=True)

        # Depth 3: Spinning Rings (Draw as line segments in 3D)
        for idx, (r_frac, w_ring, arc_l, gap) in enumerate([
                (0.47, 3, 110, 75), (0.39, 2, 75, 55), (0.31, 1, 55, 38)]):
            ring_r = int(FW * r_frac)
            base_a = self.rings_spin[idx]
            a_val  = max(0, min(255, int(self.halo_a * (1.0 - idx * 0.18))))
            col    = get_dynamic_color(hue_p + idx*15, 0.8, 1.0, a_val)
            z_depth = idx * 10
            
            for s in range(360 // (arc_l + gap)):
                start = (base_a + s * (arc_l + gap)) % 360
                
                # Draw arc as connected segments
                for sub_a in range(int(start), int(start + arc_l), 5):
                    rad1 = math.radians(sub_a)
                    rad2 = math.radians(sub_a + 5)
                    x1, y1 = self._project_3d(FCX + ring_r * math.cos(rad1), FCY + ring_r * math.sin(rad1), z_depth)
                    x2, y2 = self._project_3d(FCX + ring_r * math.cos(rad2), FCY + ring_r * math.sin(rad2), z_depth)
                    c.create_line(x1, y1, x2, y2, fill=col, width=w_ring)

        # Depth 4: Scanner Arcs
        sr = int(FW * 0.49)
        scan_a = min(255, int(self.halo_a * 1.4))
        arc_ext = 70 if self.speaking else 42
        
        col_scan1 = get_dynamic_color(hue_p, 0.8, 1.0, scan_a)
        col_scan2 = get_dynamic_color(hue_a, 1.0, 1.0, scan_a // 2)
        
        for sub_a in range(int(self.scan_angle), int(self.scan_angle + arc_ext), 5):
            rad1 = math.radians(sub_a)
            rad2 = math.radians(sub_a + 5)
            x1, y1 = self._project_3d(FCX + sr * math.cos(rad1), FCY + sr * math.sin(rad1), 15)
            x2, y2 = self._project_3d(FCX + sr * math.cos(rad2), FCY + sr * math.sin(rad2), 15)
            c.create_line(x1, y1, x2, y2, fill=col_scan1, width=3)
            
        for sub_a in range(int(self.scan2_angle), int(self.scan2_angle + arc_ext), 5):
            rad1 = math.radians(sub_a)
            rad2 = math.radians(sub_a + 5)
            x1, y1 = self._project_3d(FCX + sr * math.cos(rad1), FCY + sr * math.sin(rad1), 5)
            x2, y2 = self._project_3d(FCX + sr * math.cos(rad2), FCY + sr * math.sin(rad2), 5)
            c.create_line(x1, y1, x2, y2, fill=col_scan2, width=2)

        t_out = int(FW * 0.495)
        t_in  = int(FW * 0.472)
        a_mk  = get_dynamic_color(hue_p, 0.8, 1.0, 155)
        for deg in range(0, 360, 10):
            rad = math.radians(deg)
            inn = t_in if deg % 30 == 0 else t_in + 5
            x1, y1 = self._project_3d(FCX + t_out * math.cos(rad), FCY - t_out * math.sin(rad), 20)
            x2, y2 = self._project_3d(FCX + inn * math.cos(rad), FCY - inn * math.sin(rad), 20)
            c.create_line(x1, y1, x2, y2, fill=a_mk, width=1)

        ch_r = int(FW * 0.50)
        gap  = int(FW * 0.15)
        ch_a = get_dynamic_color(hue_p, 0.8, 1.0, int(self.halo_a * 0.55))
        for x1_base, y1_base, x2_base, y2_base in [
                (FCX - ch_r, FCY, FCX - gap, FCY), (FCX + gap, FCY, FCX + ch_r, FCY),
                (FCX, FCY - ch_r, FCX, FCY - gap), (FCX, FCY + gap, FCX, FCY + ch_r)]:
            x1, y1 = self._project_3d(x1_base, y1_base, 25)
            x2, y2 = self._project_3d(x2_base, y2_base, 25)
            c.create_line(x1, y1, x2, y2, fill=ch_a, width=1)

        blen = 22
        bc   = get_dynamic_color(hue_p, 0.8, 1.0, 200)
        hl = FCX - FW // 2; hr = FCX + FW // 2
        ht = FCY - FW // 2; hb = FCY + FW // 2
        for bx, by, sdx, sdy in [(hl, ht, 1, 1), (hr, ht, -1, 1),
                                   (hl, hb, 1, -1), (hr, hb, -1, -1)]:
            # Project crosshairs corners
            px, py = self._project_3d(bx, by, 30)
            px2, py2 = self._project_3d(bx + sdx * blen, by, 30)
            px3, py3 = self._project_3d(bx, by + sdy * blen, 30)
            c.create_line(px, py, px2, py2, fill=bc, width=2)
            c.create_line(px, py, px3, py3, fill=bc, width=2)

        if self._has_face:
            fw = int(FW * self.scale)
            if (self._face_scale_cache is None or
                    abs(self._face_scale_cache[0] - self.scale) > 0.004):
                scaled = self._face_pil.resize((fw, fw), Image.BILINEAR)
                tk_img = ImageTk.PhotoImage(scaled)
                self._face_scale_cache = (self.scale, tk_img)
            # Center face image slightly projected
            fx, fy = self._project_3d(FCX, FCY, 40)
            c.create_image(fx, fy, image=self._face_scale_cache[1])
        else:
            orb_r = int(FW * 0.27 * self.scale)
            for i in range(7, 0, -1):
                r2   = int(orb_r * i / 7)
                frac = i / 7
                ga   = max(0, min(255, int(self.halo_a * 1.1 * frac)))
                
                pts = []
                for angle in range(0, 360, 20):
                    rad = math.radians(angle)
                    px, py = self._project_3d(FCX + r2 * math.cos(rad), FCY + r2 * math.sin(rad), 35 - i*2)
                    pts.extend([px, py])
                
                c.create_polygon(pts, fill=get_dynamic_color(hue_p, 0.9, 0.4+0.6*frac, ga), outline="", smooth=True)
            
            fx, fy = self._project_3d(FCX, FCY, 40)
            c.create_text(fx, fy, text=SYSTEM_NAME,
                          fill=get_dynamic_color(hue_p, 0.8, 1.0, min(255, int(self.halo_a * 2))),
                          font=("Courier", 14, "bold"))

        HDR = 62
        c.create_rectangle(0, 0, W, HDR, fill="#00080d", outline="")
        c.create_line(0, HDR, W, HDR, fill=c_mid_solid, width=1)
        c.create_text(W // 2, 22, text=SYSTEM_NAME,
                      fill=c_pri_solid, font=("Courier", 18, "bold"))
        c.create_text(W // 2, 44, text="Just A Rather Very Intelligent System",
                      fill=c_mid_solid, font=("Courier", 9))
        c.create_text(16, 31,    text=MODEL_BADGE,
                      fill=c_dim_solid, font=("Courier", 9), anchor="w")
        c.create_text(W - 16, 31, text=time.strftime("%H:%M:%S"),
                      fill=c_pri_solid, font=("Courier", 14, "bold"), anchor="e")


        sy = FCY + FW // 2 + 45
        if self.speaking:
            stat, sc = "● SPEAKING", c_acc_solid
        else:
            sym = "●" if self.status_blink else "○"
            stat, sc = f"{sym} {self.status_text}", c_pri_solid

        c.create_text(W // 2, sy, text=stat,
                      fill=sc, font=("Courier", 11, "bold"))

        wy = sy + 22
        N  = 32
        BH = 18
        bw = 8
        total_w = N * bw
        wx0 = (W - total_w) // 2
        for i in range(N):
            hb  = random.randint(3, BH) if self.speaking else int(3 + 2 * math.sin(t * 0.08 + i * 0.55))
            col = (c_pri_solid if hb > BH * 0.6 else c_mid_solid) if self.speaking else c_dim_solid
            bx  = wx0 + i * bw
            c.create_rectangle(bx, wy + BH - hb, bx + bw - 1, wy + BH,
                                fill=col, outline="")

        c.create_rectangle(0, H - 28, W, H, fill="#00080d", outline="")
        c.create_line(0, H - 28, W, H - 28, fill=c_dim_solid, width=1)
        c.create_text(W // 2, H - 14, fill=c_dim_solid, font=("Courier", 8),
                      text="Rohit Industries  ·  CLASSIFIED  ·  MARK XXX")

    def _handle_command_input(self, event):
        text = self.command_entry.get().strip()
        if text:
            self.write_log(f"You: {text}")
            self.command_entry.delete(0, tk.END)
            if self.on_command_callback:
                self.on_command_callback(text)

    def _handle_reconnect(self):
        self.write_log("SYS: Reconnect initiated by user.")
        if self.on_reconnect_callback:
            self.on_reconnect_callback()

    def update_reminders(self, reminders: list):
        """Update the left reminders bar with the scheduled reminders."""
        self.reminder_listbox.delete(0, tk.END)
        for reminder in reminders:
            self.reminder_listbox.insert(tk.END, f"• {reminder}")

    def _toggle_mute(self):
        self.mic_muted = not self.mic_muted
        if self.mic_muted:
            self.mute_btn.config(text="MIC: MUTE", fg=C_RED)
        else:
            self.mute_btn.config(text="MIC: ON", fg=C_GREEN)

    def _set_volume(self, val):
        self.speaker_volume = val

    def write_log(self, text: str):
        self.typing_queue.append(text)
        tl = text.lower()
        self.status_text = ("PROCESSING" if tl.startswith("you:")
                            else "RESPONDING" if tl.startswith("ai:")
                            else self.status_text)
        if not self.is_typing:
            self._start_typing()

    def _start_typing(self):
        if not self.typing_queue:
            self.is_typing = False
            if not self.speaking:
                self.status_text = "ONLINE"
            return
        self.is_typing = True
        text = self.typing_queue.popleft()
        tl   = text.lower()
        tag  = "you" if tl.startswith("you:") else "ai" if tl.startswith("ai:") else "sys"
        self.log_text.configure(state="normal")
        self._type_char(text, 0, tag)

    def _type_char(self, text, i, tag):
        if i < len(text):
            self.log_text.insert(tk.END, text[i], tag)
            self.log_text.see(tk.END)
            self.root.after(8, self._type_char, text, i + 1, tag)
        else:
            self.log_text.insert(tk.END, "\n")
            self.log_text.configure(state="disabled")
            self.root.after(25, self._start_typing)

    def start_speaking(self):
        self.speaking    = True
        self.status_text = "SPEAKING"

    def stop_speaking(self):
        self.speaking    = False
        self.status_text = "ONLINE"

    def reset_ui(self):
        self.stop_speaking()
        self.typing_queue.clear()
        self.is_typing = False
        self.log_text.configure(state="normal")
        self.log_text.delete(1.0, tk.END)
        self.log_text.configure(state="disabled")
        self.status_text = "ONLINE"

    def _api_keys_exist(self):
        return API_FILE.exists()

    def wait_for_start(self):
        """Block until the user clicks START AGENT (called from main thread before starting JARVIS)."""
        while not self._agent_started:
            time.sleep(0.1)

    def _show_start_ui(self):
        self.start_frame = tk.Frame(self.root, bg="#00080d")
        self.start_frame.place(x=0, y=0, width=self.W, height=self.H)

        tk.Label(self.start_frame, text="SYSTEM STANDBY",
                 fg=C_DIM, bg="#00080d", font=("Courier", 16, "bold")).place(relx=0.5, rely=0.42, anchor="center")

        tk.Button(
            self.start_frame, text="▸  START AGENT",
            command=self._start_agent, bg=C_BG, fg=C_PRI,
            activebackground="#003344", font=("Courier", 14, "bold"),
            borderwidth=1, pady=12, padx=20
        ).place(relx=0.5, rely=0.52, anchor="center")

    def _start_agent(self):
        self.start_frame.destroy()
        self._agent_started = True
        self.status_text = "ONLINE"
        self.write_log("SYS: Systems initialised. JARVIS online.")

    def _show_setup_ui(self):
        self.setup_frame = tk.Frame(
            self.root, bg="#00080d",
            highlightbackground=C_PRI, highlightthickness=1
        )
        self.setup_frame.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(self.setup_frame, text="◈  INITIALISATION REQUIRED",
                 fg=C_PRI, bg="#00080d", font=("Courier", 13, "bold")).pack(pady=(18, 4))
        tk.Label(self.setup_frame,
                 text="Enter your Gemini API key to boot J.A.R.V.I.S.",
                 fg=C_MID, bg="#00080d", font=("Courier", 9)).pack(pady=(0, 10))

        tk.Label(self.setup_frame, text="GEMINI API KEY",
                 fg=C_DIM, bg="#00080d", font=("Courier", 9)).pack(pady=(8, 2))
        self.gemini_entry = tk.Entry(
            self.setup_frame, width=52, fg=C_TEXT, bg="#000d12",
            insertbackground=C_TEXT, borderwidth=0, font=("Courier", 10), show="*"
        )
        self.gemini_entry.pack(pady=(0, 4))

        tk.Button(
            self.setup_frame, text="▸  INITIALISE SYSTEMS",
            command=self._save_api_keys, bg=C_BG, fg=C_PRI,
            activebackground="#003344", font=("Courier", 10),
            borderwidth=0, pady=8
        ).pack(pady=14)

    def _save_api_keys(self):
        gemini = self.gemini_entry.get().strip()
        if not gemini:
            return
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(API_FILE, "w", encoding="utf-8") as f:
            json.dump({"gemini_api_key": gemini}, f, indent=4)
        self.setup_frame.destroy()
        self._api_key_ready = True
        self._show_start_ui()