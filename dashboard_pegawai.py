import sys
import os

def resource_path(relative_path):
    """Get absolute path to resource - works for dev and PyInstaller"""
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.abspath(".")
    
    return os.path.join(base_path, relative_path)

if hasattr(sys, '_MEIPASS'):
    os.environ['PATH'] = sys._MEIPASS + os.pathsep + os.environ['PATH']
    opencv_path = os.path.join(sys._MEIPASS, 'opencv')
    if os.path.exists(opencv_path):
        os.environ['PATH'] = opencv_path + os.pathsep + os.environ['PATH']

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import mysql.connector
from datetime import datetime
import random
import time
import cv2
import numpy as np
from PIL import Image, ImageTk
import subprocess
import winsound
import threading
from io import BytesIO
import socket
import requests
import urllib.request
import urllib.error
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors

try:
    from main import IntroductionScreen
except ImportError:
    IntroductionScreen = None

os.environ['OPENCV_VIDEOIO_DEBUG'] = '0'
os.environ['OPENCV_LOG_LEVEL'] = 'ERROR'

BARCODE_SUPPORT = False
cv2_barcode = None

try:
    cv2_barcode = cv2.barcode_BarcodeDetector()
    BARCODE_SUPPORT = True
    print("✅ OpenCV barcode detector is ready!")
except Exception as e:
    print(f"OpenCV barcode detector failed: {e}")
    BARCODE_SUPPORT = False

SOUND_SUCCESS = resource_path("assets/audio/success-scan.wav")
SOUND_FAILED = resource_path("assets/audio/failed-scan.wav")
SOUND_PAYMENT_SUCCESS = resource_path("assets/audio/success-payment.wav")

class MJPEGStreamReader:
    """Simplified MJPEG stream reader"""
    def __init__(self, url, timeout=5):
        self.url = url
        self.timeout = timeout
        self.is_running = False
        self.thread = None
        self.lock = threading.Lock()
        self.last_frame = None
        
    def open(self):
        """Open MJPEG stream"""
        try:
            print(f"📹 Opening MJPEG stream: {self.url}")
            self.is_running = True
            self.thread = threading.Thread(target=self._fetch_frames, daemon=True)
            self.thread.start()
            print(f"✅ MJPEG stream started")
            return True
        except Exception as e:
            print(f"❌ Failed to open: {e}")
            return False
    
    def _fetch_frames(self):
        """Fetch frames directly from URL"""
        try:
            session = requests.Session()
            session.headers.update({'User-Agent': 'Mozilla/5.0'})
            response = session.get(self.url, stream=True, timeout=self.timeout)
            
            if response.status_code != 200:
                print(f"❌ HTTP Error: {response.status_code}")
                return
            
            frame_count = 0
            buffer = b''
            
            for chunk in response.iter_content(chunk_size=32768):
                if not self.is_running:
                    break
                    
                if not chunk:
                    continue
                
                buffer += chunk
                
                while True:
                    start = buffer.find(b'\xff\xd8')  # JPEG start
                    if start == -1:
                        break
                    
                    end = buffer.find(b'\xff\xd9', start)  # JPEG end
                    if end == -1:
                        buffer = buffer[start:]
                        break
                    
                    jpeg_data = buffer[start:end+2]
                    try:
                        frame = cv2.imdecode(np.frombuffer(jpeg_data, dtype=np.uint8), cv2.IMREAD_COLOR)
                        if frame is not None and frame.size > 0:
                            with self.lock:
                                self.last_frame = frame
                            frame_count += 1
                            if frame_count % 20 == 0:
                                print(f"✅ Frames: {frame_count}")
                    except:
                        pass
                    
                    buffer = buffer[end+2:]
                    
        except Exception as e:
            print(f"❌ Stream error: {e}")
        finally:
            self.is_running = False
    
    def read(self):
        """Get latest frame"""
        with self.lock:
            if self.last_frame is not None:
                return True, self.last_frame.copy()
        return False, None
    
    def release(self):
        """Close stream"""
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=2)
        print("✅ Stream closed")

class DatabaseConnection:
    """Database connection handler with db.py fallback"""
    _use_db_module = False
    
    @staticmethod
    def get_connection():
        """Get database connection with automatic fallback"""
        try:
            return mysql.connector.connect(
                host="localhost",
                user="root",
                password="",
                database="db_kasir"
            )
        except Exception as e:
            print(f"Direct connection failed: {e}, trying db.py module...")
            try:
                from db import connect_db
                conn = connect_db()
                if conn:
                    DatabaseConnection._use_db_module = True
                    return conn
                else:
                    raise Exception("db.py connection also failed")
            except ImportError:
                raise Exception("Database connection failed and db.py not available")
    
    @staticmethod
    def execute_query(query, params=None, fetch=False):
        """Execute database query safely"""
        conn = DatabaseConnection.get_connection()
        cursor = conn.cursor()
        try:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            
            if fetch:
                result = cursor.fetchall()
                conn.close()
                return result
            else:
                conn.commit()
                last_id = cursor.lastrowid
                conn.close()
                return last_id
        except Exception as e:
            conn.close()
            raise e

def execute_query(query, params=None, fetch=False):
    """Backward compatibility wrapper"""
    return DatabaseConnection.execute_query(query, params, fetch)

class AudioPlayer:
    @staticmethod
    def play_success():
        def play():
            try:
                if os.path.exists(SOUND_SUCCESS):
                    winsound.PlaySound(SOUND_SUCCESS, winsound.SND_FILENAME | winsound.SND_ASYNC)
                else:
                    winsound.Beep(1000, 300)
                    winsound.Beep(1500, 200)
            except:
                winsound.Beep(1000, 300)
                winsound.Beep(1500, 200)
        threading.Thread(target=play, daemon=True).start()
    
    @staticmethod
    def play_failed():
        def play():
            try:
                if os.path.exists(SOUND_FAILED):
                    winsound.PlaySound(SOUND_FAILED, winsound.SND_FILENAME | winsound.SND_ASYNC)
                else:
                    winsound.Beep(800, 500)
                    winsound.Beep(600, 300)
            except:
                winsound.Beep(800, 500)
                winsound.Beep(600, 300)
        threading.Thread(target=play, daemon=True).start()
    
    @staticmethod
    def play_payment_success():
        def play():
            try:
                if os.path.exists(SOUND_PAYMENT_SUCCESS):
                    winsound.PlaySound(SOUND_PAYMENT_SUCCESS, winsound.SND_FILENAME | winsound.SND_ASYNC)
                else:
                    winsound.Beep(1200, 200)
                    winsound.Beep(1500, 200)
                    winsound.Beep(1800, 300)
                    winsound.Beep(2000, 500)
            except:
                winsound.Beep(1200, 200)
                winsound.Beep(1500, 200)
                winsound.Beep(1800, 300)
                winsound.Beep(2000, 500)
        threading.Thread(target=play, daemon=True).start()

class CameraManager:
    @staticmethod
    def get_working_camera():
        """Find first working camera (webcam only)"""
        for i in range(5):
            try:
                cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
                if cap.isOpened():
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        cap.release()
                        return i, cv2.CAP_DSHOW, f"Webcam {i}"
                cap.release()
            except:
                pass
        
        for i in range(5):
            try:
                cap = cv2.VideoCapture(i)
                if cap.isOpened():
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        cap.release()
                        return i, cv2.CAP_ANY, f"Webcam {i}"
                cap.release()
            except:
                pass
        
        return None, None, None
    
    @staticmethod
    def test_droidcam_connection():
        """Test if DroidCam is available via IP"""
        try:
            test_urls = [
                "http://localhost:4747/video",
                "http://127.0.0.1:4747/video",
                "http://localhost:4747/mjpegfeed",
                "http://127.0.0.1:4747/mjpegfeed"
            ]
            for url in test_urls:
                try:
                    response = requests.get(url, timeout=2)
                    if response.status_code == 200:
                        return True, url
                except:
                    pass
            return False, None
        except:
            return False, None
    
    @staticmethod
    def connect_droidcam_ip(ip_address, port=4747):
        """Connect to DroidCam via IP address"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex((ip_address, port))
            sock.close()
            
            if result != 0:
                print(f"❌ Cannot reach {ip_address}:{port}")
                return None, None
            
            urls = [
                f"http://{ip_address}:{port}/mjpegfeed",
                f"http://{ip_address}:{port}/video",
            ]
            
            for url in urls:
                try:
                    print(f"🔗 Trying: {url}")
                    reader = MJPEGStreamReader(url, timeout=10)
                    if reader.open():
                        print(f"⏳ Waiting for frames...")
                        for attempt in range(30):  # Wait up to 6 seconds
                            ok, frame = reader.read()
                            if ok and frame is not None:
                                print(f"✅ Got first frame from {url}!")
                                return reader, url
                            time.sleep(0.2)
                        
                        print(f"⚠️  No frames from {url}")
                        reader.release()
                except Exception as e:
                    print(f"❌ URL failed: {url} - {e}")
                    continue
            
            return None, None
        except Exception as e:
            print(f"❌ Connection error: {e}")
            return None, None
    
    @staticmethod
    def detect_droidcam_virtual():
        """Detect DroidCam virtual camera"""
        for i in range(5):
            try:
                cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
                if cap.isOpened():
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        width = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
                        height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
                        if width >= 640 and height >= 480:
                            cap.release()
                            return i, cv2.CAP_DSHOW, f"DroidCam {i}"
                cap.release()
            except:
                pass
        return None, None, None

class CameraSelectionDialog:
    def __init__(self, parent, on_camera_selected):
        self.parent = parent
        self.on_camera_selected = on_camera_selected
        self.dialog = None
        self.show_dialog()
    
    def show_dialog(self):
        self.dialog = tk.Toplevel(self.parent)
        self.dialog.title("Pilih Sumber Kamera")
        self.dialog.configure(bg='#0A0F1E')
        self.dialog.geometry("500x550")
        
        screen_width = self.dialog.winfo_screenwidth()
        screen_height = self.dialog.winfo_screenheight()
        x = (screen_width - 500) // 2
        y = (screen_height - 550) // 2
        self.dialog.geometry(f"500x550+{x}+{y}")
        
        notebook = ttk.Notebook(self.dialog)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        webcam_frame = tk.Frame(notebook, bg='#0A0F1E')
        notebook.add(webcam_frame, text="💻 Webcam")
        
        droidcam_frame = tk.Frame(notebook, bg='#0A0F1E')
        notebook.add(droidcam_frame, text="📱 DroidCam IP")
        
        help_frame = tk.Frame(notebook, bg='#0A0F1E')
        notebook.add(help_frame, text="❓ Help")
        
        self.setup_webcam_tab(webcam_frame)
        self.setup_droidcam_tab(droidcam_frame)
        self.setup_help_tab(help_frame)
        
        cancel_btn = tk.Button(self.dialog, text="❌ BATAL", 
                              font=("Inter", 12, "bold"),
                              bg='#EF4444', fg='#FFFFFF', cursor="hand2", 
                              relief=tk.FLAT, command=self.dialog.destroy)
        cancel_btn.pack(pady=10, padx=20, fill='x', ipady=8)
    
    def setup_webcam_tab(self, parent):
        tk.Label(parent, text="Deteksi webcam yang terhubung ke komputer", 
                font=("Inter", 11), bg='#0A0F1E', fg='#CBD5E1').pack(pady=15)
        
        detect_btn = tk.Button(parent, text="🔍 DETEKSI WEBCAM", 
                              font=("Inter", 12, "bold"),
                              bg='#10B981', fg='#FFFFFF', cursor="hand2", 
                              relief=tk.FLAT, command=self.detect_webcam)
        detect_btn.pack(pady=10, padx=20, fill='x', ipady=10)
        
        self.webcam_listbox = tk.Listbox(parent, font=("Inter", 11), 
                                         bg='#1E293B', fg='#F1F5F9',
                                         selectmode=tk.SINGLE, height=4)
        self.webcam_listbox.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        use_btn = tk.Button(parent, text="✅ GUNAKAN WEBCAM", 
                           font=("Inter", 12, "bold"),
                           bg='#3B82F6', fg='#FFFFFF', cursor="hand2", 
                           relief=tk.FLAT, command=self.use_selected_webcam)
        use_btn.pack(pady=10, padx=20, fill='x', ipady=10)
        
        self.detect_webcam()
    
    def setup_droidcam_tab(self, parent):
        instructions = tk.Label(parent, 
            text="📱 CARA MENGGUNAKAN DROIDCAM IP:\n\n"
                 "1. Install DroidCam di HP (Play Store)\n"
                 "2. Buka aplikasi DroidCam di HP\n"
                 "3. Pastikan HP dan PC dalam 1 WiFi\n"
                 "4. Catat IP Address yang muncul di HP\n"
                 "5. Masukkan IP Address di bawah\n\n"
                 "📱 Contoh IP: 192.168.1.100\n"
                 "🔌 Port default: 4747",
            font=("Inter", 9), bg='#0A0F1E', fg='#CBD5E1', justify=tk.LEFT)
        instructions.pack(pady=10, padx=20)
        
        ip_frame = tk.Frame(parent, bg='#0A0F1E')
        ip_frame.pack(fill=tk.X, padx=20, pady=5)
        
        tk.Label(ip_frame, text="IP Address HP:", 
                font=("Inter", 10, "bold"), bg='#0A0F1E', fg='#FFB347').pack(anchor='w')
        self.droidcam_ip = tk.Entry(ip_frame, font=("Inter", 11), 
                                   bg='#1E293B', fg='#F1F5F9',
                                   relief=tk.FLAT, highlightthickness=2)
        self.droidcam_ip.pack(fill='x', pady=5, ipady=6)
        self.droidcam_ip.insert(0, "192.168.1.100")
        
        tk.Label(ip_frame, text="Port (default: 4747):", 
                font=("Inter", 10), bg='#0A0F1E', fg='#CBD5E1').pack(anchor='w', pady=(5,0))
        self.droidcam_port = tk.Entry(ip_frame, font=("Inter", 11), 
                                     bg='#1E293B', fg='#F1F5F9',
                                     relief=tk.FLAT, highlightthickness=2)
        self.droidcam_port.pack(fill='x', pady=5, ipady=6)
        self.droidcam_port.insert(0, "4747")
        
        test_btn = tk.Button(parent, text="🔍 TEST KONEKSI", 
                            font=("Inter", 10, "bold"),
                            bg='#F59E0B', fg='#FFFFFF', cursor="hand2", 
                            relief=tk.FLAT, command=self.test_droidcam)
        test_btn.pack(pady=5, padx=20, fill='x', ipady=6)
        
        connect_btn = tk.Button(parent, text="🔗 CONNECT DROIDCAM", 
                               font=("Inter", 12, "bold"),
                               bg='#10B981', fg='#FFFFFF', cursor="hand2", 
                               relief=tk.FLAT, command=self.connect_droidcam)
        connect_btn.pack(pady=10, padx=20, fill='x', ipady=10)
        
        self.droidcam_status = tk.Label(parent, text="", 
                                       font=("Inter", 9), bg='#0A0F1E', fg='#FFB347')
        self.droidcam_status.pack(pady=5)
    
    def setup_help_tab(self, parent):
        help_text = """🔧 SOLUSI MASALAH KAMERA:

📱 DROIDCAM IP (Recommended):
1. Install DroidCam di HP
2. Buka aplikasi, catat IP
3. Masukkan IP di tab DroidCam IP
4. Klik "Test Koneksi" dulu
5. Pastikan HP & PC 1 WiFi

💻 WEBCAM:
1. Klik "Deteksi Webcam"
2. Pilih webcam yang terdeteksi

❌ Jika tetap error:
1. Gunakan INPUT BARCODE MANUAL
2. Atau INPUT NAMA PRODUK

📱 Untuk DroidCam:
- Matikan firewall sementara
- Restart aplikasi DroidCam di HP"""
        
        help_label = tk.Label(parent, text=help_text, 
                             font=("Inter", 9), bg='#0A0F1E', fg='#CBD5E1',
                             justify=tk.LEFT, wraplength=440)
        help_label.pack(pady=15, padx=20)
    
    def detect_webcam(self):
        self.webcam_listbox.delete(0, tk.END)
        
        camera_idx, backend, name = CameraManager.get_working_camera()
        
        if camera_idx is not None:
            self.webcam_listbox.insert(tk.END, f"{name} (Index: {camera_idx})")
            self.webcam_listbox.camera_id = camera_idx
            self.webcam_listbox.backend = backend
            self.webcam_listbox.camera_name = name
        else:
            self.webcam_listbox.insert(tk.END, "❌ Tidak ada webcam ditemukan")
            self.webcam_listbox.insert(tk.END, "")
            self.webcam_listbox.insert(tk.END, "💡 Gunakan tab 'DroidCam IP'")
    
    def use_selected_webcam(self):
        if hasattr(self.webcam_listbox, 'camera_id'):
            self.dialog.destroy()
            self.on_camera_selected(
                self.webcam_listbox.camera_id, 
                self.webcam_listbox.backend, 
                self.webcam_listbox.camera_name
            )
        else:
            messagebox.showwarning("Peringatan", "Tidak ada webcam yang terdeteksi!")
    
    def test_droidcam(self):
        ip = self.droidcam_ip.get().strip()
        try:
            port = int(self.droidcam_port.get().strip())
        except:
            port = 4747
        
        if not ip:
            self.droidcam_status.config(text="❌ Masukkan IP Address!", fg='#EF4444')
            return
        
        self.droidcam_status.config(text=f"🔍 Menguji koneksi ke {ip}:{port}...", fg='#FFB347')
        self.dialog.update()
        
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex((ip, port))
            sock.close()
            
            if result == 0:
                self.droidcam_status.config(text=f"✅ Port {port} terbuka! DroidCam merespon.", fg='#10B981')
            else:
                self.droidcam_status.config(text=f"❌ Tidak dapat menjangkau {ip}:{port}", fg='#EF4444')
        except Exception as e:
            self.droidcam_status.config(text=f"❌ Error: {str(e)[:40]}", fg='#EF4444')
    
    def connect_droidcam(self):
        ip = self.droidcam_ip.get().strip()
        try:
            port = int(self.droidcam_port.get().strip())
        except:
            port = 4747
        
        if not ip:
            messagebox.showwarning("Peringatan", "Masukkan IP Address!")
            return
        
        self.droidcam_status.config(text=f"🔗 Menghubungkan ke {ip}:{port}...", fg='#FFB347')
        self.dialog.update()
        
        cap, url = CameraManager.connect_droidcam_ip(ip, port)
        
        if cap:
            self.droidcam_status.config(text=f"✅ Terhubung ke DroidCam!", fg='#10B981')
            self.dialog.destroy()
            self.on_camera_selected(None, None, f"DroidCam: {ip}", 
                                   {'ip': ip, 'port': port, 'type': 'droidcam', 'reader': cap})
        else:
            self.droidcam_status.config(text=f"❌ Gagal terhubung", fg='#EF4444')
            messagebox.showerror("Error", f"Tidak dapat terhubung ke DroidCam di {ip}:{port}")
class Particle:
    def __init__(self, canvas, x, y, size, dx, dy, color):
        self.canvas = canvas
        self.x = x
        self.y = y
        self.size = size
        self.dx = dx
        self.dy = dy
        self.color = color
        self.id = canvas.create_oval(x, y, x+size, y+size, fill=color, outline='')
    
    def update_position(self, width, height):
        new_x = self.x + self.dx
        new_y = self.y + self.dy
        
        if new_x < 0 or new_x > width - self.size:
            self.dx = -self.dx
            new_x = self.x + self.dx
        
        if new_y < 0 or new_y > height - self.size:
            self.dy = -self.dy
            new_y = self.y + self.dy
        
        self.x = new_x
        self.y = new_y
        
        try:
            self.canvas.coords(self.id, new_x, new_y, 
                              new_x + self.size, new_y + self.size)
        except:
            pass

class FloatingParticles:
    def __init__(self, canvas, parent):
        self.canvas = canvas
        self.parent = parent
        self.particles = []
        self.animation_running = True
        self.colors = ['#FFB347', '#FF8C42', '#FFA559', '#FFD966', '#FFC857']
        self.update_dimensions()
        self.parent.bind('<Configure>', self.on_resize)
        self.create_particles()
        self.animate()
    
    def update_dimensions(self):
        self.width = self.parent.winfo_width()
        self.height = self.parent.winfo_height()
        if self.width < 100:
            self.width = 1400
        if self.height < 100:
            self.height = 800
        self.canvas.config(width=self.width, height=self.height)
    
    def on_resize(self, event):
        if event.widget == self.parent:
            self.update_dimensions()
    
    def create_particles(self):
        for _ in range(60):
            x = random.randint(0, max(100, self.width))
            y = random.randint(0, max(100, self.height))
            size = random.randint(2, 6)
            color = random.choice(self.colors)
            dx = random.uniform(-0.8, 0.8)
            dy = random.uniform(-0.8, 0.8)
            
            particle = Particle(self.canvas, x, y, size, dx, dy, color)
            self.particles.append(particle)
    
    def animate(self):
        if not self.animation_running:
            return
        
        try:
            if not self.canvas.winfo_exists():
                self.animation_running = False
                return
        except:
            self.animation_running = False
            return
        
        for particle in self.particles:
            particle.update_position(self.width, self.height)
        
        if self.animation_running:
            self.canvas.after(50, self.animate)

class ReceiptPrinter:

    @staticmethod
    def print_receipt(transaction_data):

        filename = f"receipt_{transaction_data['no_invoice']}.pdf"

        ReceiptPrinter.generate_receipt_pdf(
            filename,
            transaction_data
        )

        return filename


    @staticmethod
    def generate_receipt_pdf(filename, data):

        styles = getSampleStyleSheet()

        elements = []



        title = Paragraph(
            "<b>TOKO KASIR IMPIAN</b>",
            styles["Title"]
        )

        elements.append(title)


        elements.append(
            Paragraph(
                "Jl. Raya Kasir No.123<br/>Telp: (021) 1234567",
                styles["Normal"]
            )
        )

        elements.append(Spacer(1, 12))



        info_data = [

            ["No Invoice", data["no_invoice"]],
            ["Tanggal", data["tanggal"]],
            ["Kasir", data["kasir"]]

        ]


        info_table = Table(
            info_data,
            colWidths=[100, 300]
        )


        info_table.setStyle(

            TableStyle([

                ("FONT", (0,0), (-1,-1), "Helvetica", 10),
                ("BOTTOMPADDING", (0,0), (-1,-1), 6)

            ])

        )


        elements.append(info_table)

        elements.append(Spacer(1, 15))



        table_data = [

            [
                "Nama Barang",
                "Qty",
                "Harga",
                "Subtotal"
            ]

        ]


        for item in data["items"]:

            table_data.append([

                item["nama"],
                str(item["qty"]),

                f"Rp {item['harga']:,.0f}",

                f"Rp {item['subtotal']:,.0f}"

            ])


        table = Table(

            table_data,

            colWidths=[200, 50, 100, 100]

        )


        table.setStyle(

            TableStyle([

                ("BACKGROUND", (0,0), (-1,0), colors.grey),

                ("TEXTCOLOR", (0,0), (-1,0), colors.whitesmoke),

                ("FONT", (0,0), (-1,0), "Helvetica-Bold", 10),

                ("GRID", (0,0), (-1,-1), 0.5, colors.grey),

                ("ALIGN", (1,1), (-1,-1), "RIGHT"),

                ("FONT", (0,1), (-1,-1), "Helvetica", 10),

                ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.whitesmoke, colors.lightgrey])

            ])

        )


        elements.append(table)

        elements.append(Spacer(1, 20))



        total_data = [

            ["TOTAL", f"Rp {data['total']:,.0f}"],
            ["BAYAR", f"Rp {data['bayar']:,.0f}"],
            ["KEMBALI", f"Rp {data['kembali']:,.0f}"]

        ]


        total_table = Table(

            total_data,

            colWidths=[250, 150]

        )


        total_table.setStyle(

            TableStyle([

                ("FONT", (0,0), (-1,-1), "Helvetica-Bold", 11),

                ("ALIGN", (1,0), (1,-1), "RIGHT"),

                ("LINEABOVE", (0,0), (-1,0), 1, colors.black),

                ("LINEBELOW", (0,-1), (-1,-1), 1, colors.black),

                ("TOPPADDING", (0,0), (-1,-1), 6),
                ("BOTTOMPADDING", (0,0), (-1,-1), 6)

            ])

        )


        elements.append(total_table)

        elements.append(Spacer(1, 25))



        footer = Paragraph(

            "<b>TERIMA KASIH</b><br/>"
            "Barang yang sudah dibeli tidak dapat dikembalikan.",

            styles["Normal"]

        )


        elements.append(footer)



        doc = SimpleDocTemplate(

            filename,

            pagesize=A4,

            rightMargin=30,
            leftMargin=30,
            topMargin=30,
            bottomMargin=30

        )


        doc.build(elements)

class BarcodeOptionDialog:
    def __init__(self, parent, on_complete):
        self.parent = parent
        self.on_complete = on_complete
        self.dialog = None
        self.show_dialog()
    
    def show_dialog(self):
        self.dialog = tk.Toplevel(self.parent)
        self.dialog.title("Pilih Metode Input")
        self.dialog.configure(bg='#0A0F1E')
        self.dialog.transient(self.parent)  # Set as child of parent
        self.dialog.grab_set()  # Make modal
        
        width = 600
        height = 500
        screen_width = self.dialog.winfo_screenwidth()
        screen_height = self.dialog.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.dialog.geometry(f"{width}x{height}+{x}+{y}")
        
        # Add protocol handler for X button
        self.dialog.protocol("WM_DELETE_WINDOW", self.dialog.destroy)
        
        main_frame = tk.Frame(self.dialog, bg='#0A0F1E')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        tk.Label(main_frame, text="📷 INPUT PRODUK", 
                font=("Inter", 20, "bold"),
                bg='#0A0F1E', fg='#FFB347').pack(pady=(0, 20))
        
        button_frame = tk.Frame(main_frame, bg='#0A0F1E')
        button_frame.pack(fill=tk.BOTH, expand=True)
        
        if BARCODE_SUPPORT:
            scan_btn = tk.Button(button_frame, text="📷 SCAN BARCODE", 
                                font=("Inter", 14, "bold"),
                                bg='#10B981', fg='#FFFFFF', cursor="hand2", 
                                relief=tk.FLAT, command=self.scan_with_camera)
            scan_btn.pack(pady=10, padx=20, fill='x', ipady=15)
        
        manual_btn = tk.Button(button_frame, text="⌨️ INPUT BARCODE MANUAL", 
                              font=("Inter", 14, "bold"),
                              bg='#3B82F6', fg='#FFFFFF', cursor="hand2", 
                              relief=tk.FLAT, command=self.manual_input)
        manual_btn.pack(pady=10, padx=20, fill='x', ipady=15)
        
        product_btn = tk.Button(button_frame, text="📝 INPUT NAMA PRODUK", 
                               font=("Inter", 14, "bold"),
                               bg='#F59E0B', fg='#FFFFFF', cursor="hand2", 
                               relief=tk.FLAT, command=self.input_product_name)
        product_btn.pack(pady=10, padx=20, fill='x', ipady=15)
        
        cancel_btn = tk.Button(button_frame, text="❌ BATAL", 
                              font=("Inter", 12, "bold"),
                              bg='#EF4444', fg='#FFFFFF', cursor="hand2", 
                              relief=tk.FLAT, command=self.close_dialog)
        cancel_btn.pack(pady=20, padx=20, fill='x', ipady=10)
    
    def close_dialog(self):
        """Safe dialog close"""
        try:
            self.dialog.grab_release()
        except:
            pass
        try:
            self.dialog.destroy()
        except:
            pass
    
    def scan_with_camera(self):
        self.close_dialog()
        CameraSelectionDialog(self.parent, self.start_scanner)
    
    def start_scanner(self, camera_id, backend, camera_name, ip_config=None):
        BarcodeCameraScanner(self.parent, self.on_complete, camera_id, backend, camera_name, ip_config)
    
    def manual_input(self):
        self.close_dialog()
        BarcodeManualInput(self.parent, self.on_complete)
    
    def input_product_name(self):
        self.close_dialog()
        ProductNameInput(self.parent, self.on_complete)

class BarcodeCameraScanner:
    """Fast barcode scanner with DroidCam IP support"""

    def __init__(self, parent, on_complete, camera_id=None, backend=None, camera_name="Default", ip_config=None):
        self.parent = parent
        self.on_complete = on_complete
        self.camera = None
        self.scanning = True

        self.barcode_detected = None  # Last successfully detected barcode
        self.product_info = None  # Product info from database
        self.last_barcode_lookup = None  # Last barcode we looked up (even if not found)
        self.last_lookup_time = 0  # When we last performed a barcode lookup
        self.quantity = 1

        self.camera_id = camera_id if camera_id is not None else 0
        self.backend = backend if backend else cv2.CAP_DSHOW
        self.camera_name = camera_name
        self.ip_config = ip_config

        self.last_barcode_time = 0
        self.barcode_debounce_time = 3  # Keep product info displayed for 3 seconds after scan

        self.setup_ui()
        self.start_camera()



    def setup_ui(self):

        self.window = tk.Toplevel(self.parent)
        self.window.title(f"Scanner Barcode - {self.camera_name}")
        self.window.configure(bg='#0A0F1E')

        width = 1300
        height = 750

        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()

        x = (screen_width - width) // 2
        y = (screen_height - height) // 2

        self.window.geometry(f"{width}x{height}+{x}+{y}")


        main_container = tk.Frame(self.window, bg='#0A0F1E')
        main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        main_container.grid_columnconfigure(0, weight=1)
        main_container.grid_columnconfigure(1, weight=0)
        main_container.grid_rowconfigure(0, weight=1)



        left_panel = tk.Frame(main_container, bg='#0A0F1E')
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.video_frame = tk.Frame(left_panel, bg='#1E293B', relief=tk.SUNKEN, bd=2)
        self.video_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        self.video_label = tk.Label(self.video_frame, bg='#1E293B')
        self.video_label.pack(fill=tk.BOTH, expand=True)

        self.status_label = tk.Label(
            left_panel,
            text="🔍 Menunggu kamera...",
            font=("Arial", 12),
            bg='#0A0F1E',
            fg='#FFB347'
        )
        self.status_label.pack(fill=tk.X, pady=(5, 0))


        self.cam_info_label = tk.Label(
            left_panel,
            text=f"📹 {self.camera_name}",
            font=("Arial", 10),
            bg='#0A0F1E',
            fg='#CBD5E1'
        )
        self.cam_info_label.pack(fill=tk.X, pady=(2, 0))



        right_panel = tk.Frame(main_container, bg='#1E293B', relief=tk.RAISED, bd=1)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        right_panel.config(width=420)  # Increased from 380 for better label display
        right_panel.grid_propagate(False)



        image_frame = tk.Frame(right_panel, bg='#1E293B', height=200)
        image_frame.pack(fill=tk.X, padx=15, pady=(20, 10))
        image_frame.pack_propagate(False)

        self.product_image_label = tk.Label(
            image_frame,
            bg='#1E293B',
            text="🖼️\nBelum Ada Produk",
            font=("Arial", 10),
            fg='#CBD5E1'
        )
        self.product_image_label.pack(fill=tk.BOTH, expand=True)



        info_frame = tk.Frame(right_panel, bg='#1E293B')
        info_frame.pack(fill=tk.X, padx=15, pady=10)

        self.product_name_label = tk.Label(
            info_frame,
            text="Nama: -",
            font=("Arial", 12, "bold"),
            bg='#1E293B',
            fg='#FFB347',
            wraplength=370,
            justify=tk.LEFT
        )
        self.product_name_label.pack(anchor='w', pady=5, fill=tk.X)


        self.product_price_label = tk.Label(
            info_frame,
            text="Harga : -",
            font=("Arial", 12),
            bg='#1E293B',
            fg='#CBD5E1'
        )
        self.product_price_label.pack(anchor='w', pady=5)


        separator = tk.Frame(right_panel, bg='#334155', height=2)
        separator.pack(fill=tk.X, padx=15, pady=10)



        qty_section = tk.Frame(right_panel, bg='#1E293B')
        qty_section.pack(fill=tk.X, padx=15, pady=10)

        tk.Label(
            qty_section,
            text="Quantity:",
            font=("Arial", 13, "bold"),
            bg='#1E293B',
            fg='#CBD5E1'
        ).pack(anchor='w', pady=(0, 10))


        qty_control_frame = tk.Frame(qty_section, bg='#1E293B')
        qty_control_frame.pack(fill=tk.X)

        self.qty_var = tk.StringVar(self.window, value="1")


        btn_minus = tk.Button(
            qty_control_frame,
            text="−",
            font=("Arial", 16, "bold"),
            bg='#EF4444',
            fg='#FFFFFF',
            width=3,
            command=self.decrease_qty
        )
        btn_minus.pack(side=tk.LEFT, padx=(0, 10))


        self.qty_entry = tk.Entry(
            qty_control_frame,
            textvariable=self.qty_var,
            font=("Arial", 16, "bold"),
            width=6,
            justify='center',
            bg='#0F172A',
            fg='#F1F5F9',
            relief=tk.FLAT
        )
        self.qty_entry.pack(side=tk.LEFT, padx=10)


        btn_plus = tk.Button(
            qty_control_frame,
            text="+",
            font=("Arial", 16, "bold"),
            bg='#10B981',
            fg='#FFFFFF',
            width=3,
            command=self.increase_qty
        )
        btn_plus.pack(side=tk.LEFT, padx=(10, 0))



        button_frame = tk.Frame(right_panel, bg='#1E293B')
        button_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=20, padx=15)


        btn_add = tk.Button(
            button_frame,
            text="➕ TAMBAH KE KERANJANG",
            font=("Arial", 12, "bold"),
            bg='#FF8C42',
            fg='#0A0F1E',
            relief=tk.FLAT,
            command=self.add_to_cart
        )
        btn_add.pack(fill=tk.X, pady=(0, 10), ipady=10)


        btn_close = tk.Button(
            button_frame,
            text="❌ TUTUP",
            font=("Arial", 11, "bold"),
            bg='#EF4444',
            fg='#FFFFFF',
            relief=tk.FLAT,
            command=self.close_scanner
        )
        btn_close.pack(fill=tk.X, ipady=8)


        btn_change = tk.Button(
            button_frame,
            text="🔄 GANTI KAMERA",
            font=("Arial", 10, "bold"),
            bg='#3B82F6',
            fg='#FFFFFF',
            relief=tk.FLAT,
            command=self.change_camera
        )
        btn_change.pack(fill=tk.X, pady=(5, 0), ipady=8)


        self.qty_entry.bind("<Return>", lambda e: self.add_to_cart())



    def increase_qty(self):

        try:
            val = int(self.qty_var.get())
            val += 1

        except:
            val = 1

        self.qty_var.set(str(val))


    def decrease_qty(self):

        try:
            val = int(self.qty_var.get())

            if val > 1:
                val -= 1

        except:
            val = 1

        self.qty_var.set(str(val))



    def load_product_image(self, foto_data):

        try:

            if foto_data:

                img = Image.open(BytesIO(foto_data))
                img = img.resize((150,150), Image.Resampling.LANCZOS)

                photo = ImageTk.PhotoImage(img, master=self.window)

                self.product_image_label.config(image=photo, text="")
                self.product_image_label.image = photo

            else:

                self.product_image_label.config(
                    image='',
                    text="📷\nTidak Ada Foto"
                )

        except:

            self.product_image_label.config(
                image='',
                text="❌\nGagal Load"
            )



    def clear_product_display(self):
        """Clear all product display elements"""
        self.product_name_label.config(text="Nama: -")
        self.product_price_label.config(text="Harga: Rp -")
        self.product_image_label.config(image='', text="📷\nTidak Ada Foto")
        self.status_label.config(text="🔍 Arahkan ke barcode", fg="#FFB347")


    def detect_barcode(self, frame):
        """Detect barcode from frame - with proper error handling"""
        if not BARCODE_SUPPORT or cv2_barcode is None:
            return None
        
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.equalizeHist(gray)
            blur = cv2.GaussianBlur(gray, (3, 3), 0)

            ok, decoded_info, decoded_type, points = \
            cv2_barcode.detectAndDecodeMulti(blur)

            if ok and decoded_info:
                for code in decoded_info:
                    if code:
                        cleaned_code = str(code).strip()  # Remove whitespace
                        if cleaned_code:
                            return cleaned_code
        except Exception as e:
            print(f"Barcode detection error: {e}")
            return None

        return None


    def get_product_info(self, barcode):
        """Get product info from barcode - with error handling"""
        try:
            result = execute_query(
                """
                SELECT
                id_barang,
                nama_barang,
                harga,
                foto

                FROM barang

                WHERE
                barcode = %s
                OR id_barang = %s
                """,

                (barcode, barcode if barcode.isdigit() else 0),

                fetch=True
            )

            return result[0] if result else None

        except Exception as e:
            print(f"Product lookup error: {e}")
            return None



    def start_camera(self):
        """Start camera with proper DroidCam IP support"""
        try:
            if self.ip_config and self.ip_config.get("type") == "droidcam":
                self.status_label.config(
                    text=f"🔗 DroidCam {self.ip_config.get('ip')}:{self.ip_config.get('port', 4747)}",
                    fg="#10B981"
                )
                
                if 'reader' in self.ip_config:
                    self.camera = self.ip_config['reader']
                    print("✅ Using existing DroidCam stream")
                else:
                    cap, url = CameraManager.connect_droidcam_ip(
                        self.ip_config.get("ip"),
                        self.ip_config.get("port", 4747)
                    )
                    self.camera = cap
                
                if not self.camera:
                    self.status_label.config(
                        text="❌ DroidCam disconnected",
                        fg="#EF4444"
                    )
                    self.window.update()
                    self.window.after(2000, self.close_scanner)
                    return
            else:
                self.status_label.config(
                    text=f"🔍 Opening {self.camera_name}...",
                    fg="#FFB347"
                )
                self.window.update()

                self.camera = cv2.VideoCapture(
                    self.camera_id,
                    self.backend
                )

            if not self.camera:
                self.status_label.config(
                    text="❌ Camera unavailable",
                    fg="#EF4444"
                )
                self.window.update()
                self.window.after(2000, self.close_scanner)
                return
            
            if not isinstance(self.camera, MJPEGStreamReader):
                ret, test_frame = self.camera.read()
                if not ret or test_frame is None:
                    self.status_label.config(
                        text="❌ Cannot read camera",
                        fg="#EF4444"
                    )
                    self.window.update()
                    self.window.after(2000, self.close_scanner)
                    return
                
                self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

            self.status_label.config(
                text="✅ Ready - aim barcode",
                fg="#10B981"
            )
            
            self.window.update()
            self.update_frame()

        except Exception as e:
            self.status_label.config(
                text=f"❌ Error: {str(e)[:40]}",
                fg="#EF4444"
            )
            self.window.update()
            self.window.after(2000, self.close_scanner)



    def update_frame(self):
        """Update frame display"""
        if not self.scanning or not self.camera:
            return

        try:
            is_mjpeg = isinstance(self.camera, MJPEGStreamReader)
            
            ok, frame = self.camera.read()
            
            if not ok or frame is None or frame.size == 0:
                print(f"❌ Frame read failed: ok={ok}, frame is None: {frame is None}")
                delay = 50
                if self.window.winfo_exists():
                    self.window.after(delay, self.update_frame)
                return

            print(f"📹 Got frame: shape={frame.shape}, size={frame.size}")

            code = self.detect_barcode(frame)
            current_time = time.time()
            
            if code and code != self.last_barcode_lookup:
                time_since_lookup = current_time - self.last_lookup_time
                
                if time_since_lookup > 0.5:  # At least 500ms since last lookup
                    print(f"🔍 New barcode (stable): {code}")
                    self.last_barcode_lookup = code
                    self.last_lookup_time = current_time
                    self.product_info = self.get_product_info(code)

                    if self.product_info:
                        AudioPlayer.play_success()
                        nama = self.product_info[1]
                        harga = float(self.product_info[2])
                        self.product_name_label.config(text=f"Nama: {nama}")
                        self.product_price_label.config(text=f"Harga: Rp {harga:,.0f}")
                        self.load_product_image(self.product_info[3])
                        self.status_label.config(text=f"✅ {nama}", fg="#10B981")
                        self.barcode_detected = code
                        print(f"✅ Produk Ditemukan: {nama}")
                    else:
                        AudioPlayer.play_failed()
                        self.status_label.config(text="❌ Barcode tidak ditemukan", fg="#EF4444")
                        self.product_name_label.config(text="Nama: -")
                        self.product_price_label.config(text="Harga: Rp -")
                        self.product_image_label.config(image='', text="❌\nTidak ada di database")
                        self.barcode_detected = None
                        print(f"❌ Barcode {code} tidak ditemukan")
                else:
                    print(f"⏱️ Barcode unstable, waiting... ({time_since_lookup:.2f}s)")
            elif not code and self.last_barcode_lookup:
                pass  # Keep product displayed
                print(f"💫 Product info cleared after timeout")

            cv2.putText(frame, "SCAN BARCODE", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)

            try:
                print(f"📸 Converting frame: shape={frame.shape}, len={len(frame.shape)}")
                if len(frame.shape) == 3:
                    if frame.shape[2] == 3:
                        print("✅ Converting BGR to RGB...")
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    elif frame.shape[2] == 4:
                        print("✅ Converting BGRA to RGB...")
                        rgb = cv2.cvtColor(frame[:, :, :3], cv2.COLOR_BGR2RGB)
                    else:
                        print(f"❌ Unexpected channel count: {frame.shape[2]}")
                        delay = 50
                        if self.window.winfo_exists():
                            self.window.after(delay, self.update_frame)
                        return
                else:
                    print(f"❌ Unexpected frame shape: {frame.shape}")
                    delay = 50
                    if self.window.winfo_exists():
                        self.window.after(delay, self.update_frame)
                    return

                print(f"🖼️ Creating PIL image from RGB array...")
                img = Image.fromarray(rgb)
                print(f"📐 Resizing image to 900x700...")
                img_resized = img.resize((900, 700), Image.Resampling.LANCZOS)
                print(f"🔧 Creating PhotoImage...")
                imgtk = ImageTk.PhotoImage(img_resized, master=self.window)

                if self.video_label.winfo_exists():
                    print(f"📺 Updating video_label with new image...")
                    self.video_label.imgtk = imgtk
                    self.video_label.config(image=imgtk)
                    print(f"✅ Frame displayed successfully!")
                else:
                    print(f"❌ video_label doesn't exist")
            except Exception as e:
                print(f"❌ Display error: {e}")
                import traceback
                traceback.print_exc()

            delay = 30
            if self.window.winfo_exists():
                self.window.after(delay, self.update_frame)

        except Exception as e:
            print(f"❌ Update frame error: {e}")
            import traceback
            traceback.print_exc()
            if self.window and self.window.winfo_exists():
                self.window.after(50, self.update_frame)



    def add_to_cart(self):

        if not self.product_info:

            messagebox.showwarning(
                "Scan dulu",
                "Belum ada produk"
            )

            return


        try:

            qty = int(self.qty_var.get())

        except:

            qty = 1


        if self.on_complete:

            self.on_complete(

                self.barcode_detected,
                qty

            )



        self.barcode_detected = None
        self.product_info = None

        self.qty_var.set("1")

        self.product_name_label.config(
            text="Nama: -"
        )

        self.product_price_label.config(
            text="Harga: -"
        )

        self.product_image_label.config(
            image="",
            text="🖼️\nBelum Ada Produk"
        )

        self.status_label.config(
            text="🔍 Scan berikutnya...",
            fg="#FFB347"
        )



    def change_camera(self):

        self.close_scanner()

        CameraSelectionDialog(
            self.parent,
            self.reinit_scanner
        )


    def reinit_scanner(
        self,
        camera_id,
        backend,
        camera_name,
        ip_config=None
    ):

        self.camera_id = camera_id
        self.backend = backend
        self.camera_name = camera_name
        self.ip_config = ip_config

        self.cam_info_label.config(
            text=f"📹 {camera_name}"
        )

        self.start_camera()


    def close_scanner(self):

        self.scanning = False

        if self.camera:

            self.camera.release()

            self.camera = None


        if self.window:

            self.window.destroy()

class ProductPreviewDialog:
    """Auto-confirm and add product to cart immediately"""
    def __init__(self, parent, product_id, product_name, price, quantity, on_confirm):
        self.parent = parent
        self.product_id = product_id
        self.product_name = product_name
        self.price = price
        self.quantity = quantity
        self.on_confirm = on_confirm
        
        # ✅ AUTO-CONFIRM: Immediately add to cart without showing dialog
        if self.on_confirm:
            self.on_confirm()

class BarcodeManualInput:
    """Manual barcode entry with auto-add to cart"""
    def __init__(self, parent, on_complete):
        self.parent = parent
        self.on_complete = on_complete
        self.auto_confirm_id = None
        self.setup_ui()
    
    def setup_ui(self):
        self.window = tk.Toplevel(self.parent)
        self.window.title("Input Barcode Manual")
        self.window.configure(bg='#0A0F1E')
        self.window.transient(self.parent)  # Set as child of parent
        self.window.grab_set()  # Make modal
        
        # Standard window size
        width = 500
        height = 400
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        
        # Add protocol handler for X button
        self.window.protocol("WM_DELETE_WINDOW", self.close_window)
        
        main_frame = tk.Frame(self.window, bg='#0A0F1E')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=30, pady=30)
        
        tk.Label(main_frame, text="⌨️ INPUT BARCODE MANUAL", 
                font=("Inter", 16, "bold"),
                bg='#0A0F1E', fg='#FFB347').pack(pady=(0, 20))
        
        tk.Label(main_frame, text="Nomor Barcode:", 
                font=("Inter", 11), bg='#0A0F1E', fg='#CBD5E1').pack(anchor='w')
        self.barcode_entry = tk.Entry(main_frame, font=("Inter", 14), 
                                      bg='#1E293B', fg='#F1F5F9',
                                      relief=tk.FLAT, highlightthickness=2)
        self.barcode_entry.pack(pady=5, fill='x', ipady=10)
        self.barcode_entry.bind('<Return>', lambda e: self.submit_barcode())
        self.barcode_entry.focus()
        
        tk.Label(main_frame, text="Quantity:", 
                font=("Inter", 11), bg='#0A0F1E', fg='#CBD5E1').pack(anchor='w', pady=(10,0))
        
        qty_frame = tk.Frame(main_frame, bg='#0A0F1E')
        qty_frame.pack(fill=tk.X, pady=5)
        
        self.qty_var = tk.StringVar(value="1", master=self.window)
        self.qty_entry = tk.Entry(qty_frame, textvariable=self.qty_var, 
                                  font=("Inter", 14), width=10,
                                  bg='#1E293B', fg='#F1F5F9',
                                  relief=tk.FLAT, highlightthickness=2)
        self.qty_entry.pack(side=tk.LEFT, padx=5)
        
        tk.Button(qty_frame, text="-", font=("Inter", 12, "bold"),
                 bg='#EF4444', fg='#FFFFFF', width=3,
                 command=self.decrease_qty).pack(side=tk.LEFT, padx=5)
        tk.Button(qty_frame, text="+", font=("Inter", 12, "bold"),
                 bg='#10B981', fg='#FFFFFF', width=3,
                 command=self.increase_qty).pack(side=tk.LEFT, padx=5)
        
        button_frame = tk.Frame(main_frame, bg='#0A0F1E')
        button_frame.pack(fill=tk.X, pady=20)
        
        tk.Button(button_frame, text="✅ TAMBAH", 
                 font=("Inter", 12, "bold"),
                 bg='#10B981', fg='#FFFFFF', cursor="hand2",
                 command=self.submit_barcode).pack(side=tk.LEFT, expand=True, fill='x', padx=5, ipady=8)
        tk.Button(button_frame, text="❌ BATAL", 
                 font=("Inter", 12, "bold"),
                 bg='#EF4444', fg='#FFFFFF', cursor="hand2",
                 command=self.close_window).pack(side=tk.RIGHT, expand=True, fill='x', padx=5, ipady=8)
    
    def close_window(self):
        """Safe window close"""
        if self.auto_confirm_id:
            self.window.after_cancel(self.auto_confirm_id)
        try:
            self.window.grab_release()
        except:
            pass
        try:
            self.window.destroy()
        except:
            pass
    
    def increase_qty(self):
        try:
            current = int(self.qty_var.get())
            self.qty_var.set(str(current + 1))
        except:
            self.qty_var.set("1")
    
    def decrease_qty(self):
        try:
            current = int(self.qty_var.get())
            if current > 1:
                self.qty_var.set(str(current - 1))
        except:
            self.qty_var.set("1")
    
    def submit_barcode(self):
        barcode = self.barcode_entry.get().strip()
        try:
            quantity = int(self.qty_var.get())
        except:
            quantity = 1
        
        if barcode:
            # Look up product from barcode
            try:
                result = execute_query(
                    "SELECT id_barang, nama_barang, harga, foto FROM barang WHERE barcode = %s OR id_barang = %s",
                    (barcode, barcode if barcode.isdigit() else 0),
                    fetch=True
                )
                
                if result:
                    product = result[0]
                    product_id, product_name, price, foto_data = product[0], product[1], product[2], product[3] if len(product) > 3 else None
                    
                    # ✅ AUTO-ADD TO CART: Schedule auto-confirm after 600ms for user visibility
                    if self.auto_confirm_id:
                        self.window.after_cancel(self.auto_confirm_id)
                    
                    self.auto_confirm_id = self.window.after(600, 
                        lambda: self.auto_confirm(barcode, quantity))
                else:
                    messagebox.showerror("Error", f"Produk dengan barcode '{barcode}' tidak ditemukan!")
                    self.barcode_entry.select_range(0, len(barcode))
                    self.barcode_entry.focus()
            except Exception as e:
                messagebox.showerror("Error", f"Error mencari produk: {e}")
        else:
            messagebox.showwarning("Peringatan", "Masukkan barcode!")
    
    def auto_confirm(self, barcode, quantity):
        """Auto-add to cart and close dialog"""
        if self.on_complete:
            self.on_complete(barcode, quantity)
        self.close_window()

class ProductNameInput:
    """Product name entry with auto-add to cart"""
    def __init__(self, parent, on_complete):
        self.parent = parent
        self.on_complete = on_complete
        self.auto_confirm_id = None
        self.setup_ui()
    
    def setup_ui(self):
        self.window = tk.Toplevel(self.parent)
        self.window.title("Input Nama Produk")
        self.window.configure(bg='#0A0F1E')
        self.window.transient(self.parent)  # Set as child of parent
        self.window.grab_set()  # Make modal
        
        # Standard window size
        width = 500
        height = 400
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.window.geometry(f"{width}x{height}+{x}+{y}")
        
        # Add protocol handler for X button
        self.window.protocol("WM_DELETE_WINDOW", self.close_window)
        
        main_frame = tk.Frame(self.window, bg='#0A0F1E')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=30, pady=30)
        
        tk.Label(main_frame, text="📝 INPUT NAMA PRODUK", 
                font=("Inter", 16, "bold"),
                bg='#0A0F1E', fg='#FFB347').pack(pady=(0, 20))
        
        tk.Label(main_frame, text="Nama Produk:", 
                font=("Inter", 11), bg='#0A0F1E', fg='#CBD5E1').pack(anchor='w')
        self.product_entry = tk.Entry(main_frame, font=("Inter", 14), 
                                      bg='#1E293B', fg='#F1F5F9',
                                      relief=tk.FLAT, highlightthickness=2)
        self.product_entry.pack(pady=5, fill='x', ipady=10)
        self.product_entry.bind('<Return>', lambda e: self.submit_product())
        self.product_entry.focus()
        
        tk.Label(main_frame, text="Quantity:", 
                font=("Inter", 11), bg='#0A0F1E', fg='#CBD5E1').pack(anchor='w', pady=(10,0))
        
        qty_frame = tk.Frame(main_frame, bg='#0A0F1E')
        qty_frame.pack(fill=tk.X, pady=5)
        
        self.qty_var = tk.StringVar(value="1", master=self.window)
        self.qty_entry = tk.Entry(qty_frame, textvariable=self.qty_var, 
                                  font=("Inter", 14), width=10,
                                  bg='#1E293B', fg='#F1F5F9',
                                  relief=tk.FLAT, highlightthickness=2)
        self.qty_entry.pack(side=tk.LEFT, padx=5)
        
        tk.Button(qty_frame, text="-", font=("Inter", 12, "bold"),
                 bg='#EF4444', fg='#FFFFFF', width=3,
                 command=self.decrease_qty).pack(side=tk.LEFT, padx=5)
        tk.Button(qty_frame, text="+", font=("Inter", 12, "bold"),
                 bg='#10B981', fg='#FFFFFF', width=3,
                 command=self.increase_qty).pack(side=tk.LEFT, padx=5)
        
        button_frame = tk.Frame(main_frame, bg='#0A0F1E')
        button_frame.pack(fill=tk.X, pady=20)
        
        tk.Button(button_frame, text="✅ TAMBAH", 
                 font=("Inter", 12, "bold"),
                 bg='#10B981', fg='#FFFFFF', cursor="hand2",
                 command=self.submit_product).pack(side=tk.LEFT, expand=True, fill='x', padx=5, ipady=8)
        tk.Button(button_frame, text="❌ BATAL", 
                 font=("Inter", 12, "bold"),
                 bg='#EF4444', fg='#FFFFFF', cursor="hand2",
                 command=self.close_window).pack(side=tk.RIGHT, expand=True, fill='x', padx=5, ipady=8)
    
    def close_window(self):
        """Safe window close"""
        if self.auto_confirm_id:
            self.window.after_cancel(self.auto_confirm_id)
        try:
            self.window.grab_release()
        except:
            pass
        try:
            self.window.destroy()
        except:
            pass
    
    def increase_qty(self):
        try:
            current = int(self.qty_var.get())
            self.qty_var.set(str(current + 1))
        except:
            self.qty_var.set("1")
    
    def decrease_qty(self):
        try:
            current = int(self.qty_var.get())
            if current > 1:
                self.qty_var.set(str(current - 1))
        except:
            self.qty_var.set("1")
    
    def submit_product(self):
        product_name = self.product_entry.get().strip()
        try:
            quantity = int(self.qty_var.get())
        except:
            quantity = 1
        
        if product_name:
            # Look up product from name
            try:
                result = execute_query(
                    "SELECT id_barang, nama_barang, harga, foto FROM barang WHERE nama_barang LIKE %s",
                    (f"%{product_name}%",),
                    fetch=True
                )
                
                if result:
                    if len(result) > 1:
                        # Multiple products found - show selection dialog
                        self.show_product_selection(result, quantity)
                    else:
                        # Single product found - auto-add
                        product = result[0]
                        product_id, name, price, foto_data = product[0], product[1], product[2], product[3] if len(product) > 3 else None
                        
                        # ✅ AUTO-ADD TO CART: Schedule auto-confirm after 600ms for user visibility
                        if self.auto_confirm_id:
                            self.window.after_cancel(self.auto_confirm_id)
                        
                        self.auto_confirm_id = self.window.after(600, 
                            lambda: self.auto_confirm(product_name, quantity))
                else:
                    messagebox.showerror("Error", f"Produk '{product_name}' tidak ditemukan!")
            except Exception as e:
                messagebox.showerror("Error", f"Error mencari produk: {e}")
        else:
            messagebox.showwarning("Peringatan", "Masukkan nama produk!")
    
    def auto_confirm(self, product_name, quantity):
        """Auto-add to cart and close dialog"""
        if self.on_complete:
            self.on_complete(product_name, quantity)
        self.close_window()
    
    def show_product_selection(self, results, quantity):
        """Show selection dialog when multiple products found"""
        selection_window = tk.Toplevel(self.parent)
        selection_window.title("Pilih Produk")
        selection_window.configure(bg='#0A0F1E')
        selection_window.transient(self.parent)
        selection_window.grab_set()
        
        width = 600
        height = 400
        screen_width = selection_window.winfo_screenwidth()
        screen_height = selection_window.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        selection_window.geometry(f"{width}x{height}+{x}+{y}")
        
        main_frame = tk.Frame(selection_window, bg='#0A0F1E')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        tk.Label(main_frame, text="⚠️  PILIH PRODUK (Ditemukan Multiple)", 
                font=("Inter", 14, "bold"),
                bg='#0A0F1E', fg='#FFB347').pack(pady=(0, 15))
        
        # Listbox for product selection
        listbox_frame = tk.Frame(main_frame, bg='#0A0F1E')
        listbox_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        scrollbar = tk.Scrollbar(listbox_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        listbox = tk.Listbox(listbox_frame, bg='#1E293B', fg='#F1F5F9', 
                            font=("Inter", 11), yscrollcommand=scrollbar.set)
        scrollbar.config(command=listbox.yview)
        listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        # Add items to listbox
        for product in results:
            product_id, name, price = product[0], product[1], product[2]
            listbox.insert(tk.END, f"[{product_id}] {name} - Rp {price:,.0f}")
        
        def select_product():
            selection = listbox.curselection()
            if selection:
                product = results[selection[0]]
                product_id, name, price, foto_data = product[0], product[1], product[2], product[3] if len(product) > 3 else None
                
                # ✅ AUTO-ADD TO CART: Schedule auto-confirm after 600ms for user visibility
                if self.auto_confirm_id:
                    self.window.after_cancel(self.auto_confirm_id)
                
                self.auto_confirm_id = self.window.after(600, 
                    lambda: self.auto_confirm(name, quantity))
            
            try:
                selection_window.grab_release()
            except:
                pass
            try:
                selection_window.destroy()
            except:
                pass
        
        button_frame = tk.Frame(main_frame, bg='#0A0F1E')
        button_frame.pack(fill=tk.X, pady=15)
        
        tk.Button(button_frame, text="✅ PILIH", 
                 font=("Inter", 12, "bold"),
                 bg='#10B981', fg='#FFFFFF', cursor="hand2",
                 command=select_product).pack(side=tk.LEFT, expand=True, fill='x', padx=5, ipady=8)
        tk.Button(button_frame, text="❌ BATAL", 
                 font=("Inter", 12, "bold"),
                 bg='#EF4444', fg='#FFFFFF', cursor="hand2",
                 command=lambda: (selection_window.destroy(), self.close_window())).pack(side=tk.RIGHT, expand=True, fill='x', padx=5, ipady=8)

class HeaderComponent:
    def __init__(self, parent):
        self.parent = parent
        self.frame = tk.Frame(parent, bg='#FF8C42', height=100)
        self.frame.pack(fill=tk.X)
        self.frame.pack_propagate(False)
        self.create_widgets()
    
    def create_widgets(self):
        tk.Label(self.frame, text="💵", font=("Inter", 45),
                bg='#FF8C42', fg='#0A0F1E').pack(side=tk.LEFT, padx=(30, 10), pady=20)
        tk.Label(self.frame, text="Aplikasi Kasir", 
                font=("Inter", 26, "bold"),
                bg='#FF8C42', fg='#0A0F1E').pack(side=tk.LEFT, pady=25)
        self.clock_label = tk.Label(self.frame, font=("Inter", 14, "bold"),
                                    bg='#FF8C42', fg='#0A0F1E')
        self.clock_label.pack(side=tk.RIGHT, padx=30)
        self.update_clock()
    
    def update_clock(self):
        current_time = datetime.now().strftime("%H:%M:%S")
        current_date = datetime.now().strftime("%d/%m/%Y")
        self.clock_label.config(text=f"🕐 {current_time}\n📅 {current_date}")
        self.frame.after(1000, self.update_clock)

class InputPanel:
    def __init__(self, parent, on_add_item, on_logout, on_scan_barcode):
        self.parent = parent
        self.on_add_item = on_add_item
        self.on_logout = on_logout
        self.on_scan_barcode = on_scan_barcode
        self.frame = tk.Frame(parent, bg='#1E293B', relief=tk.RAISED, bd=0)
        self.create_widgets()
    
    def create_widgets(self):
        self.frame.pack(side=tk.LEFT, fill=tk.BOTH, padx=(0, 20), pady=10)
        self.frame.pack_propagate(False)
        self.frame.config(width=350)
        
        tk.Label(self.frame, text="💸 TRANSAKSI", font=("Inter", 18, "bold"),
                bg='#1E293B', fg='#FFB347').pack(pady=(20, 15))
        
        self.btn_barcode = tk.Button(self.frame, text="💵 INPUT", font=("Inter", 13, "bold"),
                                     bg='#3B82F6', fg='#FFFFFF', cursor="hand2", relief=tk.FLAT,
                                     command=self.on_scan_barcode)
        self.btn_barcode.pack(pady=10, padx=20, fill='x', ipady=8)
        
        tk.Label(self.frame, text="", font=("Inter", 10),
                bg='#1E293B', fg='#CBD5E1').pack()
        
        self.btn_logout = tk.Button(self.frame, text="🚪 LOGOUT", font=("Inter", 14, "bold"),
                                    bg='#EF4444', fg='#FFFFFF', cursor="hand2", relief=tk.FLAT,
                                    command=self.on_logout)
        self.btn_logout.pack(pady=20, padx=20, fill='x', ipady=8)

class CartItem:
    def __init__(self, id_barang, nama_barang, jumlah, harga_satuan, tree_id):
        self.id_barang = id_barang
        self.nama_barang = nama_barang
        self.jumlah = jumlah
        self.harga_satuan = harga_satuan
        self.tree_id = tree_id
    
    def get_subtotal(self):
        return self.jumlah * self.harga_satuan
    
    def update_quantity(self, new_qty):
        self.jumlah = new_qty
        return self.get_subtotal()
    
    def to_tree_values(self):
        return (
            self.id_barang,
            self.nama_barang,
            self.jumlah,
            f"Rp {self.harga_satuan:,.0f}",
            f"Rp {self.get_subtotal():,.0f}",
            "✏️ Edit  🗑️ Hapus"
        )

class CartPanel:
    def __init__(self, parent, on_payment):
        self.parent = parent
        self.on_payment = on_payment
        self.cart_items = []
        self.total_belanja = 0
        self.frame = tk.Frame(parent, bg='#1E293B')
        self.create_widgets()
    
    def create_widgets(self):
        self.frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        tk.Label(self.frame, text="🛒 KERANJANG BELANJA", font=("Inter", 18, "bold"),
                bg='#1E293B', fg='#FFB347').pack(pady=15)
        
        tree_frame = tk.Frame(self.frame, bg='#1E293B')
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        scrollbar = ttk.Scrollbar(tree_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        columns = ("id", "nama", "qty", "harga", "subtotal", "aksi")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", 
                                  yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.tree.yview)
        
        headings = {"id": "ID", "nama": "Nama Barang", "qty": "Qty", 
                   "harga": "Harga", "subtotal": "Subtotal", "aksi": "Aksi"}
        for col, text in headings.items():
            self.tree.heading(col, text=text)
        
        widths = {"id": 60, "nama": 200, "qty": 80, "harga": 120, "subtotal": 150, "aksi": 120}
        for col, width in widths.items():
            self.tree.column(col, width=width)
        
        self.tree.pack(fill=tk.BOTH, expand=True)
        
        total_frame = tk.Frame(self.frame, bg='#1E293B')
        total_frame.pack(fill=tk.X, padx=10, pady=10)
        
        self.label_total = tk.Label(total_frame, text="Total: Rp 0", 
                                   font=("Inter", 24, "bold"), bg='#1E293B', fg='#10B981')
        self.label_total.pack(side=tk.RIGHT)
        
        self.btn_bayar = tk.Button(self.frame, text="💵 BAYAR", font=("Inter", 16, "bold"),
                                   bg='#10B981', fg='#FFFFFF', cursor="hand2", relief=tk.FLAT,
                                   command=self.on_payment)
        self.btn_bayar.pack(pady=15, padx=10, fill='x', ipady=10)
    
    def add_item(self, barang, qty):
        subtotal = qty * float(barang[2])
        self.total_belanja += subtotal
        
        item_id = len(self.cart_items)
        cart_item = CartItem(barang[0], barang[1], qty, float(barang[2]), item_id)
        self.cart_items.append(cart_item)
        
        self.tree.insert('', 'end', iid=item_id, values=cart_item.to_tree_values())
        self.update_total()
        return cart_item
    
    def update_item(self, item_id, new_qty):
        if 0 <= item_id < len(self.cart_items):
            old_subtotal = self.cart_items[item_id].get_subtotal()
            self.total_belanja -= old_subtotal
            new_subtotal = self.cart_items[item_id].update_quantity(new_qty)
            self.total_belanja += new_subtotal
            self.tree.item(item_id, values=self.cart_items[item_id].to_tree_values())
            self.update_total()
            return True
        return False
    
    def delete_item(self, item_id):
        if 0 <= item_id < len(self.cart_items):
            subtotal = self.cart_items[item_id].get_subtotal()
            self.total_belanja -= subtotal
            self.tree.delete(item_id)
            self.cart_items.pop(item_id)
            
            for i, item in enumerate(self.cart_items):
                item.tree_id = i
                self.tree.item(i, values=item.to_tree_values())
            
            self.update_total()
            return True
        return False
    
    def update_total(self):
        self.label_total.config(text=f"Total: Rp {self.total_belanja:,.0f}")
    
    def get_total(self):
        return self.total_belanja
    
    def get_items(self):
        return self.cart_items
    
    def clear_cart(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.cart_items = []
        self.total_belanja = 0
        self.update_total()
    
    def get_selected_item(self, event):
        region = self.tree.identify_region(event.x, event.y)
        if region == "cell":
            column = self.tree.identify_column(event.x)
            item = self.tree.identify_row(event.y)
            if item and column == '#6':
                return int(item)
        return None

class DashboardKasir:
    def __init__(self, root, user_id=None, username=None):
        self.root = root
        self.current_user_id = user_id if user_id is not None else self.get_current_user_id()
        self.current_username = username if username else f"Kasir {self.current_user_id}"
        self.root.title(f"✨ Aplikasi Kasir ✨ | {self.current_username}")
        self.root.geometry("1400x800")
        self.root.configure(bg='#0A0F1E')
        
        self.root.bind('<F11>', self.toggle_fullscreen)
        self.is_fullscreen = False
        
        self.setup_background()
        self.header = HeaderComponent(root)
        self.setup_main_content()
        self.last_transaction = None
        
        self.root.deiconify()
    
    def setup_background(self):
        self.bg_canvas = tk.Canvas(self.root, bg='#0A0F1E', highlightthickness=0)
        self.bg_canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.root.after(100, lambda: setattr(self, 'particles', 
                                            FloatingParticles(self.bg_canvas, self.root)))
    
    def setup_main_content(self):
        main_frame = tk.Frame(self.root, bg='#0A0F1E')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)
        
        self.input_panel = InputPanel(
            main_frame, 
            on_add_item=self.add_item,
            on_logout=self.logout,
            on_scan_barcode=self.show_barcode_options
        )
        
        self.cart_panel = CartPanel(main_frame, on_payment=self.process_payment)
        self.cart_panel.tree.bind('<ButtonRelease-1>', self.on_item_click)
    
    def get_current_user_id(self):
        try:
            result = execute_query(
                "SELECT id_user FROM user WHERE role='kasir' LIMIT 1",
                fetch=True
            )
            return result[0][0] if result else 4
        except:
            return 4
    
    def show_barcode_options(self):
        BarcodeOptionDialog(self.root, self.on_product_input)
    
    def on_product_input(self, search_term, quantity):
        if search_term:
            try:
                result = execute_query(
                    "SELECT id_barang, nama_barang, harga FROM barang WHERE nama_barang LIKE %s OR id_barang = %s OR barcode = %s",
                    (f"%{search_term}%", search_term if search_term.isdigit() else 0, search_term),
                    fetch=True
                )
                
                if result:
                    barang = result[0]
                    self.cart_panel.add_item(barang, quantity)
                    AudioPlayer.play_success()
                    messagebox.showinfo("Sukses", f"{barang[1]} x{quantity} ditambahkan!")
                else:
                    AudioPlayer.play_failed()
                    messagebox.showerror("Error", f"Produk '{search_term}' tidak ditemukan!")
            except Exception as e:
                messagebox.showerror("Error", f"Error: {e}")
    
    def toggle_fullscreen(self, event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes('-fullscreen', self.is_fullscreen)
    
    def add_item(self):
        pass
    
    def on_item_click(self, event):
        item_id = self.cart_panel.get_selected_item(event)
        if item_id is not None:
            self.show_item_actions(item_id)
    
    def show_item_actions(self, item_id):
        items = self.cart_panel.get_items()
        if item_id < len(items):
            item = items[item_id]
            action = messagebox.askquestion("Aksi", 
                f"Item: {item.nama_barang}\n\nPilih 'Yes' untuk EDIT\nPilih 'No' untuk HAPUS")
            if action == 'yes':
                self.edit_item(item_id, item)
            else:
                self.delete_item(item_id)
    
    def edit_item(self, item_id, item):
        new_qty = simpledialog.askinteger("Edit Quantity", 
            f"Item: {item.nama_barang}\nQuantity: {item.jumlah}\n\nQuantity baru:")
        if new_qty and new_qty > 0:
            if self.cart_panel.update_item(item_id, new_qty):
                messagebox.showinfo("Sukses", "Item diupdate!")
    
    def delete_item(self, item_id):
        if messagebox.askyesno("Konfirmasi", "Yakin hapus item ini?"):
            if self.cart_panel.delete_item(item_id):
                messagebox.showinfo("Sukses", "Item dihapus!")
    
    def process_payment(self):
        total = self.cart_panel.get_total()
        
        if total <= 0:
            messagebox.showwarning("Warning", "Tidak ada transaksi!")
            return
        
        bayar = simpledialog.askinteger("Pembayaran", 
                                        f"Total: Rp {total:,.0f}\nJumlah Bayar:")
        
        if bayar and bayar >= total:
            kembali = bayar - total
            
            try:
                no_invoice = f"INV{datetime.now().strftime('%Y%m%d%H%M%S')}"
                
                query = """INSERT INTO transaksi_penjualan 
                          (no_invoice, tanggal_transaksi, id_user, total_harga, bayar) 
                          VALUES (%s, %s, %s, %s, %s)"""
                
                id_transaksi = execute_query(
                    query,
                    (no_invoice, datetime.now(), self.current_user_id, total, bayar)
                )
                
                transaction_data = {
                    'no_invoice': no_invoice,
                    'tanggal': datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
                    'kasir': self.current_username,
                    'items': [],
                    'total': total,
                    'bayar': bayar,
                    'kembali': kembali
                }
                
                for item in self.cart_panel.get_items():
                    detail_query = """INSERT INTO detail_penjualan 
                                     (id_transaksi, id_barang, jumlah, harga_satuan) 
                                     VALUES (%s, %s, %s, %s)"""
                    execute_query(
                        detail_query,
                        (id_transaksi, item.id_barang, item.jumlah, item.harga_satuan)
                    )
                    
                    transaction_data['items'].append({
                        'nama': item.nama_barang,
                        'qty': item.jumlah,
                        'harga': item.harga_satuan,
                        'subtotal': item.get_subtotal()
                    })
                
                self.last_transaction = transaction_data
                AudioPlayer.play_payment_success()
                
                print_receipt = messagebox.askyesno("Sukses", 
                    f"Pembayaran berhasil!\nNo Invoice: {no_invoice}\nKembali: Rp {kembali:,.0f}\n\nCetak struk?")
                
                if print_receipt:
                    filename = ReceiptPrinter.print_receipt(transaction_data)
                    messagebox.showinfo("Info", f"Struk: {filename}")
                    try:
                        os.startfile(filename, "print")
                    except:
                        pass
                
                self.cart_panel.clear_cart()
                
            except Exception as err:
                messagebox.showerror("Error", f"Gagal simpan: {err}")
        elif bayar:
            messagebox.showerror("Error", "Bayar kurang!")
    
    def logout(self):
        if messagebox.askyesno("Logout", "Yakin logout?"):
            try:
                self.root.destroy()
                
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                
                try:
                    from login import Login
                    
                    new_root = tk.Tk()
                    try:
                        new_root.iconbitmap('assets/img/cashier.ico')
                    except:
                        pass
                    
                    login_app = Login(new_root)
                    new_root.mainloop()
                    
                except ImportError as ie:
                    print(f"Import error: {ie}")
                    try:
                        from login import run as run_login
                        run_login()
                    except:
                        messagebox.showerror("Error", "Failed to load login screen")
                        sys.exit(1)
                    
            except Exception as e:
                print(f"Logout error: {e}")
                try:
                    self.root.destroy()
                except:
                    pass
                sys.exit(1)
if __name__ == '__main__':
    root = tk.Tk()
    try:
        root.iconbitmap('assets/img/cashier.ico')
    except:
        pass
    user_id = None
    username = None
    if len(sys.argv) >= 3:
        try:
            user_id = int(sys.argv[1])
        except ValueError:
            user_id = None
        username = sys.argv[2]
    app = DashboardKasir(root, user_id, username)
    root.mainloop()