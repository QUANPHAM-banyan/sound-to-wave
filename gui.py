import os
import threading
import wave
import tkinter as tk
from tkinter import ttk, filedialog, colorchooser, messagebox

import numpy as np
from PIL import Image, ImageDraw, ImageTk
import sounddevice as sd
from pydub import AudioSegment


# Các bộ màu mẫu (Template)
COLOR_TEMPLATES = {
    "Tùy chỉnh từng thanh": None,
    "Xanh Cyan Hiện Đại": ["#00D2FF"],
    "Đỏ Rực Năng Động": ["#FF2A5F"],
    "Tím Neon": ["#B829EA"],
    "Vàng Gold": ["#FFD000"],
    "Cầu Vồng Nhiều Màu": ["#FF2A5F", "#FF8C00", "#FFD000", "#00E676", "#00D2FF", "#7C4DFF", "#E040FB"],
    "Gradient Xanh -> Tím": ["#00F5D4", "#00BBF9", "#4361EE", "#7209B7", "#F72585"],
    "Gradient Đỏ -> Vàng (Lửa)": ["#FF0055", "#FF5400", "#FF9E00", "#FFDD00"],
    "Trắng Tinh Khiết": ["#FFFFFF"],
}


def hex_to_rgba(hex_color):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4)) + (255,)


class SoundWaveGifApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Tạo GIF Sóng Âm Nền Trong Suốt")
        self.root.geometry("1000x700")
        self.root.minsize(800, 600)
        self.root.resizable(True, True)

        # Trạng thái thu âm
        self.is_recording = False
        self.recorded_frames = []
        self.sample_rate = 44100
        self.audio_file_path = tk.StringVar(value="")

        # Cấu hình sóng âm
        self.num_bars_var = tk.IntVar(value=15)
        self.template_var = tk.StringVar(value="Cầu Vồng Nhiều Màu")
        self.fps_var = tk.IntVar(value=24)
        self.sensitivity_var = tk.IntVar(value=40)
        self.gif_width_var = tk.IntVar(value=540)
        self.gif_height_var = tk.IntVar(value=200)
        self.bar_colors = []

        self._build_ui()
        self._apply_template()

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, padding=12)
        main_frame.pack(fill="both", expand=True)
        panes = ttk.Panedwindow(main_frame, orient="horizontal")
        panes.pack(fill="both", expand=True)

        # Hai vùng có thể thay đổi tỷ lệ bằng cách kéo thanh chia ở giữa.
        left_col = ttk.Frame(panes, width=410)

        # Cột phải chiếm phần còn lại
        right_col = ttk.LabelFrame(main_frame, text="Tùy chỉnh Sóng Âm & Màu Sắc", padding=10)
        panes.add(left_col, weight=1)
        panes.add(right_col, weight=1)

        # ================= CỘT TRÁI: TABS NGUỒN ÂM THANH =================
        notebook = ttk.Notebook(left_col)
        notebook.pack(fill="x", pady=(0, 10))

        # --- TAB 1: MICROPHONE ---
        tab_mic = ttk.Frame(notebook, padding=15)
        notebook.add(tab_mic, text="  1. Thu từ Micro  ")

        self.mic_status_label = ttk.Label(
            tab_mic, text="Sẵn sàng thu âm từ Micro", font=("Arial", 11, "bold"), foreground="#0077B6"
        )
        self.mic_status_label.pack(pady=(5, 15))

        btn_mic_frame = ttk.Frame(tab_mic)
        btn_mic_frame.pack()

        self.btn_start_mic = ttk.Button(
            btn_mic_frame, text="🎙 Bắt đầu thu", command=self.start_recording, width=18
        )
        self.btn_start_mic.grid(row=0, column=0, padx=5)

        self.btn_stop_mic = ttk.Button(
            btn_mic_frame, text="⏹ Dừng & Xuất GIF", command=self.stop_and_export_mic, width=18, state="disabled"
        )
        self.btn_stop_mic.grid(row=0, column=1, padx=5)

        ttk.Label(
            tab_mic,
            text="* Khi xuất sẽ tạo 1 file .GIF (không nền) và 1 file .WAV\n.",
            foreground="#555555",
            justify="center",
        ).pack(pady=(15, 0))

        # --- TAB 2: FILE ÂM THANH ---
        tab_file = ttk.Frame(notebook, padding=15)
        notebook.add(tab_file, text="  2. Từ File Âm Thanh  ")

        file_row = ttk.Frame(tab_file)
        file_row.pack(fill="x", pady=(5, 10))

        ttk.Entry(file_row, textvariable=self.audio_file_path, state="readonly").pack(
            side="left", fill="x", expand=True, padx=(0, 5)
        )
        ttk.Button(file_row, text="Chọn File...", command=self.browse_audio_file).pack(side="right")

        self.btn_export_file = ttk.Button(
            tab_file, text="✨ Tạo GIF từ File Âm Thanh", command=self.export_from_file, width=26
        )
        self.btn_export_file.pack(pady=(10, 5))

        ttk.Label(
            tab_file, text="Hỗ trợ định dạng: .mp3, .wav, .m4a, .ogg, .flac", foreground="#555555"
        ).pack()

        # ================= KHUNG XEM TRƯỚC (PREVIEW) =================
        preview_frame = ttk.LabelFrame(left_col, text="Xem trước kiểu dáng & màu sắc (Nền caro = Trong suốt)", padding=10)
        preview_frame.pack(fill="both", expand=True)

        self.preview_canvas = tk.Canvas(preview_frame, height=150, highlightthickness=0)
        self.preview_canvas.pack(fill="both", expand=True, pady=5)
        self.preview_canvas.bind("<Configure>", lambda e: self._draw_preview())

        # Thanh trạng thái tiến trình
        self.progress_var = tk.StringVar(value="Trạng thái: Sẵn sàng")
        ttk.Label(left_col, textvariable=self.progress_var, foreground="#2B9348", font=("Arial", 10, "bold")).pack(
            anchor="w", pady=(5, 0)
        )

        # ================= CỘT PHẢI: TÙY CHỈNH MÀU & SỐ THANH =================
        # Chọn Template
        ttk.Label(right_col, text="Chọn Template màu:").pack(anchor="w")
        template_combo = ttk.Combobox(
            right_col,
            textvariable=self.template_var,
            values=list(COLOR_TEMPLATES.keys()),
            state="readonly",
        )
        template_combo.pack(fill="x", pady=(2, 10))
        template_combo.bind("<<ComboboxSelected>>", lambda e: self._apply_template())

        # Số lượng thanh
        bar_count_frame = ttk.Frame(right_col)
        bar_count_frame.pack(fill="x", pady=(0, 5))
        ttk.Label(bar_count_frame, text="Số lượng thanh sóng:").pack(side="left")
        self.bar_count_label = ttk.Label(bar_count_frame, text="15 thanh", font=("Arial", 10, "bold"))
        self.bar_count_label.pack(side="right")

        bar_slider = ttk.Scale(
            right_col,
            from_=5,
            to=45,
            orient="horizontal",
            command=self._on_bar_count_change,
        )
        bar_slider.set(15)
        bar_slider.pack(fill="x", pady=(0, 10))

        # Độ nhạy mic/âm thanh
        sens_frame = ttk.Frame(right_col)
        sens_frame.pack(fill="x")
        ttk.Label(sens_frame, text="Độ nhạy biên độ sóng:").pack(side="left")
        self.sens_label = ttk.Label(sens_frame, text="40")
        self.sens_label.pack(side="right")

        sens_slider = ttk.Scale(
            right_col,
            from_=20,
            to=65,
            orient="horizontal",
            command=lambda v: (self.sensitivity_var.set(int(float(v))), self.sens_label.config(text=str(int(float(v))))),
        )
        sens_slider.set(40)
        sens_slider.pack(fill="x", pady=(0, 10))

        # Kích thước ảnh GIF xuất ra
        size_frame = ttk.Frame(right_col)
        size_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(size_frame, text="Kích thước GIF (px):").pack(side="left")
        ttk.Label(size_frame, text="Rộng").pack(side="left", padx=(10, 3))
        ttk.Spinbox(size_frame, from_=100, to=4096, increment=10, textvariable=self.gif_width_var, width=6).pack(side="left")
        ttk.Label(size_frame, text="Cao").pack(side="left", padx=(8, 3))
        ttk.Spinbox(size_frame, from_=50, to=4096, increment=10, textvariable=self.gif_height_var, width=6).pack(side="left")

        # Danh sách chọn màu từng thanh (Có thanh cuộn)
        ttk.Label(right_col, text="Chỉnh màu riêng từng thanh (Bấm vào ô màu):").pack(anchor="w", pady=(5, 5))

        list_container = ttk.Frame(right_col)
        list_container.pack(fill="both", expand=True)

        # Đặt scrollbar trước ở bên phải để không bao giờ bị canvas che khuất
        scrollbar = ttk.Scrollbar(list_container, orient="vertical")
        scrollbar.pack(side="right", fill="y")

        self.color_canvas = tk.Canvas(
            list_container,
            highlightthickness=1,
            highlightbackground="#CCCCCC",
            yscrollcommand=scrollbar.set,
        )
        self.color_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=self.color_canvas.yview)

        self.scrollable_bars_frame = ttk.Frame(self.color_canvas)
        self.scrollable_bars_frame.bind(
            "<Configure>", lambda e: self.color_canvas.configure(scrollregion=self.color_canvas.bbox("all"))
        )
        self._bars_window = self.color_canvas.create_window((0, 0), window=self.scrollable_bars_frame, anchor="nw")
        self.color_canvas.bind("<Configure>", lambda e: self.color_canvas.itemconfigure(self._bars_window, width=e.width))

        # Cuộn bằng Trackpad / chuột trên macOS
        def _on_mousewheel(event):
            self.color_canvas.yview_scroll(int(-1 * event.delta), "units")

        self.color_canvas.bind("<Enter>", lambda e: self.color_canvas.bind_all("<MouseWheel>", _on_mousewheel))
        self.color_canvas.bind("<Leave>", lambda e: self.color_canvas.unbind_all("<MouseWheel>"))

        # Kích hoạt cuộn bằng con lăn chuột / Trackpad macOS khi di chuột vào danh sách
        def _on_mousewheel(event):
            # Trên macOS event.delta trả về số nguyên nhỏ (-1, 1, -2, 2...)
            self.color_canvas.yview_scroll(int(-1 * event.delta), "units")

        def _bind_wheel(event):
            self.color_canvas.bind_all("<MouseWheel>", _on_mousewheel)

        def _unbind_wheel(event):
            self.color_canvas.unbind_all("<MouseWheel>")

        self.color_canvas.bind("<Enter>", _bind_wheel)
        self.color_canvas.bind("<Leave>", _unbind_wheel)


    # ================= LOGIC MÀU SẮC & PREVIEW =================
    def _on_bar_count_change(self, val):
        count = int(float(val))
        if count != self.num_bars_var.get():
            self.num_bars_var.set(count)
            self.bar_count_label.config(text=f"{count} thanh")
            self._apply_template()

    def _apply_template(self):
        count = self.num_bars_var.get()
        tpl_name = self.template_var.get()
        palette = COLOR_TEMPLATES.get(tpl_name)

        if palette:
            if len(palette) == 1:
                self.bar_colors = [palette[0]] * count
            else:
                # Nội suy dải màu mượt mà qua số thanh
                self.bar_colors = []
                for i in range(count):
                    pos = i * (len(palette) - 1) / max(1, count - 1)
                    idx = int(pos)
                    frac = pos - idx
                    c1 = hex_to_rgba(palette[idx])
                    c2 = hex_to_rgba(palette[min(idx + 1, len(palette) - 1)])
                    r = int(c1[0] + (c2[0] - c1[0]) * frac)
                    g = int(c1[1] + (c2[1] - c1[1]) * frac)
                    b = int(c1[2] + (c2[2] - c1[2]) * frac)
                    self.bar_colors.append(f"#{r:02x}{g:02x}{b:02x}")
        else:
            # Nếu đang ở chế độ tùy chỉnh thì giữ màu cũ, thêm mặc định nếu tăng số thanh
            while len(self.bar_colors) < count:
                self.bar_colors.append("#00D2FF")
            self.bar_colors = self.bar_colors[:count]

        self._rebuild_bar_color_buttons()
        self._draw_preview()

    def _rebuild_bar_color_buttons(self):
        for widget in self.scrollable_bars_frame.winfo_children():
            widget.destroy()

        for i, color in enumerate(self.bar_colors):
            row = ttk.Frame(self.scrollable_bars_frame, padding=(6, 3))
            row.pack(fill="x")

            ttk.Label(row, text=f"Thanh {i + 1:02d}:", width=11).pack(side="left")

            # Dùng Label thay Button để macOS hiển thị chuẩn màu nền
            color_swatch = tk.Label(
                row,
                bg=color,
                width=14,
                height=1,
                relief="solid",
                borderwidth=1,
                cursor="pointinghand",
            )
            color_swatch.pack(side="left", padx=6)
            color_swatch.bind("<Button-1>", lambda e, idx=i: self._pick_single_bar_color(idx))

            ttk.Label(row, text=color.upper(), foreground="#555555").pack(side="left", padx=6)

    def _pick_single_bar_color(self, idx):
        chosen = colorchooser.askcolor(color=self.bar_colors[idx], title=f"Chọn màu cho Thanh {idx + 1}")
        if chosen[1]:
            self.bar_colors[idx] = chosen[1]
            self.template_var.set("Tùy chỉnh từng thanh")
            self._rebuild_bar_color_buttons()
            self._draw_preview()

    def _draw_preview(self):
        self.preview_canvas.delete("all")
        canvas_w = max(1, self.preview_canvas.winfo_width())
        canvas_h = max(1, self.preview_canvas.winfo_height())
        # Giữ tỷ lệ preview cố định 380:200; chỉ co đều khi khung nhỏ hơn.
        scale = min(canvas_w / 380, canvas_h / 200)
        w, h = max(1, int(380 * scale)), max(1, int(200 * scale))
        offset_x = (canvas_w - w) // 2
        offset_y = (canvas_h - h) // 2

        # Vẽ nền bàn cờ biểu thị vùng trong suốt
        grid = max(1, int(16 * scale))
        for y in range(0, h, grid):
            for x in range(0, w, grid):
                fill = "#E0E0E0" if ((x // grid) + (y // grid)) % 2 == 0 else "#FFFFFF"
                self.preview_canvas.create_rectangle(offset_x + x, offset_y + y, offset_x + min(x + grid, w), offset_y + min(y + grid, h), fill=fill, outline="")

        # Vẽ sóng mẫu
        count = len(self.bar_colors)
        bar_w = max(1, int(max(1, min(14, int((380 - 40) / (count * 1.8)))) * scale))
        gap = max(1, int(max(3, int(min(14, int((380 - 40) / (count * 1.8))) * 0.8)) * scale))
        total_w = count * bar_w + (count - 1) * gap
        start_x = (w - total_w) // 2

        for i, color in enumerate(self.bar_colors):
            env = np.sin(np.pi * (i + 0.5) / count)
            wave_val = 0.4 + 0.6 * abs(np.sin(i * 0.7 + 0.5))
            bar_h = int((16 + (200 - 40) * env * wave_val) * scale)

            x0 = offset_x + start_x + i * (bar_w + gap)
            y0 = offset_y + (h - bar_h) // 2
            x1 = x0 + bar_w
            y1 = y0 + bar_h
            self.preview_canvas.create_rectangle(x0, y0, x1, y1, fill=color, outline="")

    # ================= LOGIC THU MIC =================
    def start_recording(self):
        self.recorded_frames = []
        self.is_recording = True
        self.btn_start_mic.config(state="disabled")
        self.btn_stop_mic.config(state="normal")
        self.mic_status_label.config(text="🔴 ĐANG THU ÂM... Hãy nói vào mic!", foreground="#D90429")
        self.progress_var.set("Trạng thái: Đang ghi âm từ micro...")

        def record_thread():
            def callback(indata, frames, time_info, status):
                if self.is_recording:
                    self.recorded_frames.append(indata.copy())

            try:
                with sd.InputStream(samplerate=self.sample_rate, channels=1, dtype="float32", callback=callback):
                    while self.is_recording:
                        sd.sleep(100)
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("Lỗi Micro", f"Không thể mở micro:\n{e}"))
                self.is_recording = False

        threading.Thread(target=record_thread, daemon=True).start()

    def stop_and_export_mic(self):
        self.is_recording = False
        self.btn_start_mic.config(state="normal")
        self.btn_stop_mic.config(state="disabled")
        self.mic_status_label.config(text="Sẵn sàng thu âm từ Micro", foreground="#0077B6")

        if not self.recorded_frames:
            messagebox.showwarning("Cảnh báo", "Chưa thu được dữ liệu âm thanh nào!")
            return

        save_gif = filedialog.asksaveasfilename(
            title="Lưu file GIF sóng âm",
            defaultextension=".gif",
            initialfile="mic_soundwave.gif",
            filetypes=[("GIF Image", "*.gif")],
        )
        if not save_gif:
            self.progress_var.set("Trạng thái: Đã hủy lưu file.")
            return

        audio_data = np.concatenate(self.recorded_frames, axis=0).flatten()

        # Tự động lưu kèm file WAV cùng tên để ghép tiếng vào video
        save_wav = os.path.splitext(save_gif)[0] + ".wav"
        with wave.open(save_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes((np.clip(audio_data, -1.0, 1.0) * 32767).astype(np.int16).tobytes())

        self._run_gif_generation_async(audio_data, self.sample_rate, save_gif, extra_msg=f"\nFile âm thanh đi kèm: {os.path.basename(save_wav)}")

    # ================= LOGIC FILE ÂM THANH =================
    def browse_audio_file(self):
        path = filedialog.askopenfilename(
            title="Chọn file âm thanh",
            filetypes=[("Audio Files", "*.mp3 *.wav *.m4a *.ogg *.flac"), ("All Files", "*.*")],
        )
        if path:
            self.audio_file_path.set(path)

    def export_from_file(self):
        in_path = self.audio_file_path.get()
        if not in_path or not os.path.exists(in_path):
            messagebox.showwarning("Thiếu file", "Vui lòng chọn file âm thanh trước!")
            return

        default_name = os.path.splitext(os.path.basename(in_path))[0] + "_wave.gif"
        save_gif = filedialog.asksaveasfilename(
            title="Lưu file GIF sóng âm",
            defaultextension=".gif",
            initialfile=default_name,
            filetypes=[("GIF Image", "*.gif")],
        )
        if not save_gif:
            return

        self.progress_var.set("Trạng thái: Đang đọc file âm thanh...")
        self.btn_export_file.config(state="disabled")

        def load_and_process():
            try:
                audio = AudioSegment.from_file(in_path).set_channels(1)
                sr = audio.frame_rate
                samples = np.array(audio.get_array_of_samples(), dtype=np.float32)
                samples /= float(1 << (8 * audio.sample_width - 1))
                self._generate_gif_core(samples, sr, save_gif)
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("Lỗi xử lý", f"Không thể đọc file âm thanh:\n{e}"))
                self.root.after(0, lambda: self.progress_var.set("Trạng thái: Lỗi xử lý!"))
            finally:
                self.root.after(0, lambda: self.btn_export_file.config(state="normal"))

        threading.Thread(target=load_and_process, daemon=True).start()

    # ================= LÕI RENDER GIF KHÔNG NỀN =================
    def _run_gif_generation_async(self, audio_data, sr, output_gif, extra_msg=""):
        self.progress_var.set("Trạng thái: Đang render từng khung hình GIF...")
        threading.Thread(
            target=lambda: self._generate_gif_core(audio_data, sr, output_gif, extra_msg), daemon=True
        ).start()

    def _generate_gif_core(self, audio_data, sr, output_gif, extra_msg=""):
        try:
            fps = self.fps_var.get()
            num_bars = len(self.bar_colors)
            rgba_colors = [hex_to_rgba(c) for c in self.bar_colors]
            sensitivity = self.sensitivity_var.get()

            width = max(100, min(4096, int(self.gif_width_var.get())))
            height = max(50, min(4096, int(self.gif_height_var.get())))
            bar_width = max(4, min(14, int((width - 40) / (num_bars * 1.8))))
            bar_gap = max(3, int(bar_width * 0.8))
            total_width = num_bars * bar_width + (num_bars - 1) * bar_gap
            start_x = (width - total_width) // 2

            hop_length = int(sr / fps)
            n_fft = 2048
            window = np.hanning(n_fft)
            num_frames = max(1, len(audio_data) // hop_length)

            # Chia tần số giọng nói đối xứng từ giữa tỏa ra 2 bên
            half = num_bars // 2
            num_bins = half + 1
            freqs = np.fft.rfftfreq(n_fft, 1 / sr)
            bin_edges = np.geomspace(80, 4000, num_bins + 1)

            frames_img = []
            prev_heights = np.zeros(num_bars)

            for f in range(num_frames):
                if f % 10 == 0:
                    pct = int((f / num_frames) * 100)
                    self.root.after(0, lambda p=pct: self.progress_var.set(f"Trạng thái: Đang vẽ GIF... {p}%"))

                start = f * hop_length
                chunk = audio_data[start : start + n_fft]
                if len(chunk) < n_fft:
                    chunk = np.pad(chunk, (0, n_fft - len(chunk)))

                spectrum = np.abs(np.fft.rfft(chunk * window))
                band_energies = []
                for b in range(num_bins):
                    mask = (freqs >= bin_edges[b]) & (freqs < bin_edges[b + 1])
                    val = np.mean(spectrum[mask]) if np.any(mask) else 0.0
                    band_energies.append(val)

                band_db = 20 * np.log10(np.array(band_energies) + 1e-6)
                norm_bands = np.clip((band_db + sensitivity) / (sensitivity + 10), 0.0, 1.0)

                if num_bars % 2 == 1:
                    sym_bands = np.concatenate([norm_bands[1:][::-1], norm_bands[:1], norm_bands[1:]])
                else:
                    sym_bands = np.concatenate([norm_bands[1:][::-1], norm_bands[1:]])

                smoothed = np.where(sym_bands > prev_heights, sym_bands, prev_heights * 0.72 + sym_bands * 0.28)
                prev_heights = smoothed

                img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                draw = ImageDraw.Draw(img)

                for i in range(num_bars):
                    envelope = 0.45 + 0.55 * np.sin(np.pi * (i + 0.5) / num_bars)
                    bar_h = int(14 + (height - 36) * smoothed[i] * envelope)

                    x0 = start_x + i * (bar_width + bar_gap)
                    y0 = (height - bar_h) // 2
                    x1 = x0 + bar_width
                    y1 = y0 + bar_h

                    draw.rounded_rectangle([x0, y0, x1, y1], radius=bar_width // 2, fill=rgba_colors[i])

                frames_img.append(img)

            self.root.after(0, lambda: self.progress_var.set("Trạng thái: Đang nén file GIF..."))
            frames_img[0].save(
                output_gif,
                save_all=True,
                append_images=frames_img[1:],
                duration=int(1000 / fps),
                loop=0,
                disposal=2,
            )

            self.root.after(0, lambda: self.progress_var.set("Trạng thái: Hoàn tất xuất GIF!"))
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "Thành công", f"Đã xuất file GIF không nền tại:\n{output_gif}{extra_msg}"
                ),
            )
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Lỗi", f"Có lỗi khi xuất GIF:\n{e}"))
            self.root.after(0, lambda: self.progress_var.set("Trạng thái: Thất bại!"))


if __name__ == "__main__":
    root = tk.Tk()
    app = SoundWaveGifApp(root)
    root.mainloop()
