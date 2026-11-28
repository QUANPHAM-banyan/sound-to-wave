import time
import wave
import numpy as np
import sounddevice as sd
from PIL import Image, ImageDraw

# --- CẤU HÌNH ---
DURATION = 10                   # Thời gian thu âm (giây) - sửa tùy ý
SAMPLE_RATE = 44100
FPS = 24
NUM_BARS = 19                  # Số cột sóng (nên để số lẻ để đối xứng)
WIDTH, HEIGHT = 480, 180
BAR_WIDTH = 10
BAR_GAP = 10
BAR_COLOR = (0, 210, 255, 255) # Màu xanh cyan (R, G, B, Alpha)

OUTPUT_GIF = "mic_wave.gif"
OUTPUT_WAV = "mic_audio.wav"   # Lưu kèm tiếng để bạn ghép vào video cho khớp

# --- 1. THU ÂM TỪ MIC ---
print(f"Chuẩn bị thu âm trong {DURATION} giây... Hãy bắt đầu nói!")
audio_frames = []

def audio_callback(indata, frames, time_info, status):
    audio_frames.append(indata.copy())

with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=audio_callback):
    for i in range(DURATION, 0, -1):
        print(f"Đang thu... còn {i}s")
        time.sleep(1)

print("Đã thu xong! Đang xử lý tạo sóng âm GIF...")
audio_data = np.concatenate(audio_frames, axis=0).flatten()

# Lưu file WAV để ghép vào video nếu cần
with wave.open(OUTPUT_WAV, "wb") as wf:
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(SAMPLE_RATE)
    wf.writeframes((np.clip(audio_data, -1.0, 1.0) * 32767).astype(np.int16).tobytes())

# --- 2. PHÂN TÍCH TẦN SỐ & VẼ GIF ---
hop_length = int(SAMPLE_RATE / FPS)
n_fft = 2048
window = np.hanning(n_fft)
num_frames = len(audio_data) // hop_length

# Chia dải tần số giọng nói (80Hz - 4000Hz) thành các cột đối xứng
half = NUM_BARS // 2
num_bins = half + 1
freqs = np.fft.rfftfreq(n_fft, 1 / SAMPLE_RATE)
bin_edges = np.geomspace(80, 4000, num_bins + 1)

frames_img = []
prev_heights = np.zeros(NUM_BARS)
total_width = NUM_BARS * BAR_WIDTH + (NUM_BARS - 1) * BAR_GAP
start_x = (WIDTH - total_width) // 2

for f in range(num_frames):
    start = f * hop_length
    chunk = audio_data[start : start + n_fft]
    if len(chunk) < n_fft:
        chunk = np.pad(chunk, (0, n_fft - len(chunk)))

    # Tính phổ FFT
    spectrum = np.abs(np.fft.rfft(chunk * window))
    band_energies = []
    for b in range(num_bins):
        mask = (freqs >= bin_edges[b]) & (freqs < bin_edges[b + 1])
        val = np.mean(spectrum[mask]) if np.any(mask) else 0.0
        band_energies.append(val)

    # Chuyển sang thang dB và chuẩn hóa [0, 1]
    band_db = 20 * np.log10(np.array(band_energies) + 1e-6)
    norm_bands = np.clip((band_db + 35) / 45, 0.0, 1.0)

    # Xếp đối xứng: âm trầm ở giữa, âm cao tỏa 2 bên
    sym_bands = np.concatenate([norm_bands[1:][::-1], norm_bands[:1], norm_bands[1:]])

    # Làm mượt chuyển động lên/xuống
    smoothed = np.where(sym_bands > prev_heights, sym_bands, prev_heights * 0.7 + sym_bands * 0.3)
    prev_heights = smoothed

    # Vẽ khung hình nền trong suốt
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    for i in range(NUM_BARS):
        envelope = 0.45 + 0.55 * np.sin(np.pi * (i + 0.5) / NUM_BARS)
        bar_height = int(12 + (HEIGHT - 30) * smoothed[i] * envelope)

        x0 = start_x + i * (BAR_WIDTH + BAR_GAP)
        y0 = (HEIGHT - bar_height) // 2
        x1 = x0 + BAR_WIDTH
        y1 = y0 + bar_height

        draw.rounded_rectangle([x0, y0, x1, y1], radius=BAR_WIDTH // 2, fill=BAR_COLOR)

    frames_img.append(img)

# Xuất file GIF
frames_img[0].save(
    OUTPUT_GIF,
    save_all=True,
    append_images=frames_img[1:],
    duration=int(1000 / FPS),
    loop=0,
    disposal=2,
)
print(f"Xong! Đã lưu '{OUTPUT_GIF}' (nền trong suốt) và '{OUTPUT_WAV}' (âm thanh gốc).")