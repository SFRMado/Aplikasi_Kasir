import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
import math
import subprocess
import sys
import os

try:
    from login import run as run_login
except ImportError:
    run_login = None

class ParticleBackground:
    def __init__(self, canvas, parent):
        self.canvas = canvas
        self.parent = parent
        self.particles = []
        self.flow_field = []
        self.animation_running = True
        self.animation_id = None  # Track animation callback ID
        
        self.particle_count = 150
        self.max_speed = 1.8
        self.noise_scale = 0.0035
        
        self.update_dimensions()
        self.parent.bind('<Configure>', self.on_resize)
        self.init_flow_field()
        self.create_particles()
        self.animate()
    
    def update_dimensions(self):
        self.width = self.parent.winfo_width()
        self.height = self.parent.winfo_height()
        if self.width < 100:
            self.width = 800
        if self.height < 100:
            self.height = 600
        self.canvas.config(width=self.width, height=self.height)
    
    def on_resize(self, event):
        if event.widget == self.parent:
            self.update_dimensions()
            self.init_flow_field()
    
    def init_flow_field(self):
        cols = math.ceil(self.width / 20)
        rows = math.ceil(self.height / 20)
        total = cols * rows
        self.flow_field = [{'x': 0, 'y': 0} for _ in range(total)]
    
    def create_particles(self):
        self.particles = []
        for _ in range(self.particle_count):
            x = random.randint(0, max(100, self.width))
            y = random.randint(0, max(100, self.height))
            size = random.uniform(2, 5)
            colors = ['#FFB347', '#FF8C42', '#FFA559', '#FFD966', '#FFC857', '#FF6F3C']
            color = random.choice(colors)
            particle = self.canvas.create_oval(x, y, x+size, y+size, fill=color, outline='')
            self.particles.append({
                'id': particle,
                'x': x,
                'y': y,
                'vx': random.uniform(-0.8, 0.8),
                'vy': random.uniform(-0.8, 0.8),
                'size': size,
                'alpha': random.uniform(0.3, 0.7),
                'color': color
            })
    
    def update_flow_field(self, time_val):
        if not self.flow_field:
            return
        for i in range(len(self.flow_field)):
            angle_x = (i % 40) * self.noise_scale * 2.2
            angle_y = (i // 40) * self.noise_scale * 2.2
            n1 = math.sin(angle_x * 1.7 + time_val * 0.0008) * math.cos(angle_y * 1.2 + time_val * 0.0005)
            n2 = math.sin(angle_y * 2.1 - time_val * 0.001) * 0.8
            n3 = math.sin((angle_x + angle_y) * 1.2 + time_val * 0.0012) * 0.6
            angle = n1 * 1.8 + n2 + n3
            self.flow_field[i] = {'x': math.cos(angle * math.pi) * 0.7, 'y': math.sin(angle * math.pi) * 0.7}
    
    def get_flow_at_position(self, x, y):
        if not self.flow_field:
            return {'x': 0, 'y': 0}
        cols = math.ceil(self.width / 20)
        rows = math.ceil(self.height / 20)
        col = min(max(int(x / 20), 0), cols - 1)
        row = min(max(int(y / 20), 0), rows - 1)
        idx = row * cols + col
        if 0 <= idx < len(self.flow_field):
            return self.flow_field[idx]
        return {'x': 0, 'y': 0}
    
    def draw_background(self, time_val):
        for i in range(100):
            y = i * self.height / 100
            intensity = int(10 + (i / 100) * 20)
            color = f'#{intensity:02x}{intensity+5:02x}{intensity+10:02x}'
            self.canvas.create_line(0, y, self.width, y, fill=color)
        
        for i in range(20):
            x = (math.sin(time_val * 0.0003 + i) * 0.2 + 0.5) * self.width
            y = (math.cos(time_val * 0.0002 + i * 2) * 0.15 + 0.5) * self.height
            rad = 50 + math.sin(time_val * 0.001 + i) * 20
            
            colors = ['#1a0a00', '#2a1500', '#3a2000', '#4a2a00', '#5a3500']
            color = colors[i % len(colors)]
            self.canvas.create_oval(x-rad, y-rad, x+rad, y+rad, 
                                    fill=color, outline='', stipple='gray50')
    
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
        
        time_val = time.time() * 1000
        self.update_flow_field(time_val)
        
        self.canvas.delete("all")
        self.draw_background(time_val)
        
        for i in range(len(self.particles)):
            for j in range(i + 1, len(self.particles)):
                dx = self.particles[i]['x'] - self.particles[j]['x']
                dy = self.particles[i]['y'] - self.particles[j]['y']
                dist = math.hypot(dx, dy)
                if dist < 80:
                    self.canvas.create_line(self.particles[i]['x'], self.particles[i]['y'],
                                           self.particles[j]['x'], self.particles[j]['y'],
                                           fill='#FFD966', width=1)
        
        for p in self.particles:
            flow = self.get_flow_at_position(p['x'], p['y'])
            p['vx'] += flow['x'] * 0.15
            p['vy'] += flow['y'] * 0.15
            
            spd = math.hypot(p['vx'], p['vy'])
            if spd > self.max_speed:
                p['vx'] = (p['vx'] / spd) * self.max_speed
                p['vy'] = (p['vy'] / spd) * self.max_speed
            
            p['x'] += p['vx']
            p['y'] += p['vy']
            
            margin = 20
            if p['x'] < margin:
                p['x'] = margin
                p['vx'] *= -0.6
            if p['x'] > self.width - p['size'] - margin:
                p['x'] = self.width - p['size'] - margin
                p['vx'] *= -0.6
            if p['y'] < margin:
                p['y'] = margin
                p['vy'] *= -0.6
            if p['y'] > self.height - p['size'] - margin:
                p['y'] = self.height - p['size'] - margin
                p['vy'] *= -0.6
            
            self.canvas.create_oval(p['x'], p['y'], p['x'] + p['size'], p['y'] + p['size'],
                                   fill=p['color'], outline='')
        
        if self.animation_running:
            self.animation_id = self.canvas.after(50, self.animate)
    
    def stop(self):
        self.animation_running = False
        if self.animation_id:
            try:
                self.canvas.after_cancel(self.animation_id)
            except:
                pass

class IntroductionScreen:
    def __init__(self, root):
        print("🟢 [DEBUG] IntroductionScreen.__init__ started")  # DEBUG
        self.root = root
        self.animation_ids = []  # Track all animation callbacks
        self.root.title("Selamat Datang di Aplikasi Kasir")
        self.root.geometry("1200x800")
        self.root.configure(bg='#0A0F1E')
        self.root.overrideredirect(True)  # Remove window decorations for intro
        
        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth() // 2) - (1200 // 2)
        y = (self.root.winfo_screenheight() // 2) - (800 // 2)
        self.root.geometry(f"1200x800+{x}+{y}")
        
        self.bg_canvas = tk.Canvas(root, bg='#0A0F1E', highlightthickness=0)
        self.bg_canvas.place(x=0, y=0, width=1200, height=800)
        self.particles = ParticleBackground(self.bg_canvas, root)
        
        self.create_intro_content()
        
        self.root.update()
        self.root.deiconify()  # Ensure window is shown
        self.root.lift()       # Bring to front
        self.root.focus()      # Set focus
        self.root.update()     # Update display
        print("🟢 [DEBUG] Window made visible")  # DEBUG
        
        print("🟢 [DEBUG] Starting intro animations")  # DEBUG
        self.start_intro_animation()
    
    def create_intro_content(self):
        self.container = tk.Frame(self.root, bg='#1E293B', bd=0)
        self.container.place(relx=0.5, rely=0.5, anchor='center', width=700, height=500)
        
        self.logo_label = tk.Label(self.container, text="🛒", font=("Arial", 90),
                                   bg='#1E293B', fg='#FF8C42')
        self.logo_label.pack(pady=(50, 20))
        
        self.title_frame = tk.Frame(self.container, bg='#1E293B')
        self.title_frame.pack()
        
        self.title_parts = []
        for part in ["Aplikasi", ".", "Kasir"]:
            label = tk.Label(self.title_frame, text=part, font=("Arial", 52, "bold"),
                            bg='#1E293B')
            self.title_parts.append(label)
        
        self.title_parts[0].config(fg='#FFFFFF')
        self.title_parts[0].pack(side=tk.LEFT)
        self.title_parts[1].config(fg='#FF8C42')
        self.title_parts[1].pack(side=tk.LEFT)
        self.title_parts[2].config(fg='#FFFFFF')
        self.title_parts[2].pack(side=tk.LEFT)
        
        self.tagline = tk.Label(self.container, text="✨ Selamat Datang di Aplikasi Kasir ✨", 
                                font=("Arial", 16), bg='#1E293B', fg='#CBD5E6')
        self.tagline.pack(pady=20)
        
        self.loading_frame = tk.Frame(self.container, bg='#1E293B')
        self.loading_frame.pack(pady=40)
        
        self.loading_bar = tk.Canvas(self.loading_frame, width=400, height=8, 
                                     bg='#334155', highlightthickness=0)
        self.loading_bar.pack()
        self.progress = self.loading_bar.create_rectangle(0, 0, 0, 8, fill='#FF8C42')
        
        self.loading_text = tk.Label(self.loading_frame, text="Loading magnificent features...", 
                                     font=("Arial", 10), bg='#1E293B', fg='#5B6E8C')
        self.loading_text.pack(pady=10)
        
        self.messages = [
            "⚡ Initializing lightning-fast transactions...",
            "🔒 Activating bank-grade security...",
            "📊 Loading smart analytics engine...",
            "☁️ Connecting to cloud sync...",
            "✨ Preparing your magical experience...",
            "🎯 Almost there...",
            "🚀 Launching App..."
        ]
        self.message_index = 0
    
    def start_intro_animation(self):
        self.animate_logo()
        
        self.shimmer_title()
        
        self.pulse_tagline()
        
        self.animate_loading(0)
    
    def animate_logo(self):
        current_size = 90
        direction = 1
        
        def pulse():
            nonlocal current_size, direction
            if not hasattr(self, 'logo_label') or not self.logo_label.winfo_exists():
                return
            current_size += direction * 3
            if current_size >= 100:
                direction = -1
            elif current_size <= 85:
                direction = 1
            self.logo_label.config(font=("Arial", current_size))
            callback_id = self.root.after(80, pulse)
            self.animation_ids.append(callback_id)
        
        pulse()
    
    def shimmer_title(self):
        colors = ['#FFFFFF', '#FFD966', '#FF8C42', '#FFD966', '#FFFFFF']
        index = 0
        
        def shimmer():
            nonlocal index
            if not hasattr(self, 'title_parts') or not self.title_parts:
                return
            self.title_parts[0].config(fg=colors[index % len(colors)])
            self.title_parts[2].config(fg=colors[(index + 2) % len(colors)])
            index += 1
            callback_id = self.root.after(300, shimmer)
            self.animation_ids.append(callback_id)
        
        shimmer()
    
    def pulse_tagline(self):
        def pulse():
            if not hasattr(self, 'tagline') or not self.tagline.winfo_exists():
                return
            current_color = self.tagline.cget('fg')
            new_color = '#FFD966' if current_color == '#CBD5E6' else '#CBD5E6'
            self.tagline.config(fg=new_color)
            callback_id = self.root.after(1000, pulse)
            self.animation_ids.append(callback_id)
        
        pulse()
    
    def animate_loading(self, progress):
        if progress <= 100:
            width = (progress / 100) * 400
            self.loading_bar.coords(self.progress, 0, 0, width, 8)
            
            if progress % 15 == 0 and progress > 0:
                if self.message_index < len(self.messages):
                    self.loading_text.config(text=self.messages[self.message_index])
                    self.message_index += 1
            
            callback_id = self.root.after(25, lambda: self.animate_loading(progress + 1))
            self.animation_ids.append(callback_id)
        else:
            self.complete_intro()
    
    def complete_intro(self):
        self.loading_text.config(text="✨ Ready! Redirecting to login... ✨")
        self.loading_text.config(fg='#FFD966')
        
        self.create_confetti()
        
        callback_id = self.root.after(1500, self.redirect_to_main)
        self.animation_ids.append(callback_id)
    
    def create_confetti(self):
        confetti_canvas = tk.Canvas(self.root, bg='black', highlightthickness=0)
        confetti_canvas.place(x=0, y=0, width=1200, height=800)
        
        particles = []
        for _ in range(200):
            x = random.randint(0, 1200)
            y = random.randint(0, 800)
            size = random.randint(4, 8)
            color = f'#{random.randint(100, 255):02x}{random.randint(100, 255):02x}{random.randint(100, 255):02x}'
            particle = confetti_canvas.create_rectangle(x, y, x+size, y+size, fill=color, outline='')
            particles.append({
                'id': particle,
                'x': x,
                'y': y,
                'dx': random.uniform(-5, 5),
                'dy': random.uniform(-12, -3),
                'gravity': 0.4
            })
        
        def animate_confetti():
            for particle in particles:
                particle['x'] += particle['dx']
                particle['y'] += particle['dy']
                particle['dy'] += particle['gravity']
                try:
                    confetti_canvas.coords(particle['id'], particle['x'], particle['y'],
                                          particle['x']+6, particle['y']+6)
                except:
                    pass
            if confetti_canvas.winfo_exists():
                callback_id = confetti_canvas.after(50, animate_confetti)
                self.animation_ids.append(callback_id)
        
        animate_confetti()
        callback_id = self.root.after(1500, confetti_canvas.destroy)
        self.animation_ids.append(callback_id)
    
    def redirect_to_main(self):
        """Redirect to login.py (login form)"""
        print("🔴 [DEBUG] redirect_to_main() called - transitioning to login")  # DEBUG
        
        self.cleanup_animations()
        
        self.particles.stop()
        
        self.root.withdraw()  # Hide window first
        self.root.update()
        
        try:
            self.root.destroy()
        except:
            pass
        
        try:
            if run_login:
                run_login()
            else:
                base_path = os.path.dirname(os.path.abspath(__file__))
                login_path = os.path.join(base_path, "login.py")
                
                if os.path.exists(login_path):
                    subprocess.Popen([sys.executable, login_path])
                else:
                    messagebox.showerror("Error", "Login module not found!")
                    sys.exit(1)
        except Exception as e:
            print(f"Error launching login: {e}")
            messagebox.showerror("Error", f"Failed to launch login:\n{str(e)}")
            sys.exit(1)
    
    def cleanup_animations(self):
        """Cancel all scheduled animation callbacks"""
        for callback_id in self.animation_ids:
            try:
                self.root.after_cancel(callback_id)
            except:
                pass
        self.animation_ids = []
    
    def create_fallback_login(self):
        """Create a simple login window if login.py doesn't exist"""
        login_root = tk.Tk()
        login_root.title("Aplikasi Kasir")
        login_root.geometry("500x400")
        login_root.configure(bg='#0A0F1E')
        
        frame = tk.Frame(login_root, bg='#1E293B')
        frame.pack(expand=True, fill='both', padx=50, pady=50)
        
        tk.Label(frame, text="🔐", font=("Arial", 50),
                bg='#1E293B', fg='#FF8C42').pack(pady=20)
        tk.Label(frame, text="LOGIN", font=("Arial", 24, "bold"),
                bg='#1E293B', fg='#FFFFFF').pack()
        
        tk.Label(frame, text="Username", font=("Arial", 11),
                bg='#1E293B', fg='#CBD5E1').pack(pady=(20, 5))
        username = tk.Entry(frame, font=("Arial", 12), bg='#0F172A', fg='#F1F5F9')
        username.pack(pady=5, ipady=8)
        
        tk.Label(frame, text="Password", font=("Arial", 11),
                bg='#1E293B', fg='#CBD5E1').pack(pady=(10, 5))
        password = tk.Entry(frame, show="*", font=("Arial", 12), bg='#0F172A', fg='#F1F5F9')
        password.pack(pady=5, ipady=8)
        
        def do_login():
            messagebox.showinfo("Demo", f"Welcome {username.get()}!\nThis is a demo login.")
        
        tk.Button(frame, text="SIGN IN", font=("Arial", 12, "bold"),
                 bg='#FF8C42', fg='#0A0F1E', cursor="hand2", relief=tk.FLAT,
                 command=do_login).pack(pady=20, ipadx=30, ipady=8)
        
        login_root.mainloop()

if __name__ == '__main__':
    print("🟢 [DEBUG] main.py __main__ block executed")  # DEBUG
    
    show_login = "--show-login" in sys.argv
    print(f"🟢 [DEBUG] show_login={show_login}, sys.argv={sys.argv}")  # DEBUG
    
    if show_login:
        print("🟢 [DEBUG] Skipping intro, going directly to login")  # DEBUG
        try:
            if run_login:
                run_login()
            else:
                base_path = os.path.dirname(os.path.abspath(__file__))
                login_path = os.path.join(base_path, "login.py")
                
                if os.path.exists(login_path):
                    if sys.platform == 'win32':
                        subprocess.Popen(
                            [sys.executable, login_path],
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
                        )
                    else:
                        subprocess.Popen([sys.executable, login_path])
                else:
                    messagebox.showerror("Error", "Login module not found!")
                    sys.exit(1)
        except Exception as e:
            print(f"Error launching login: {e}")
            messagebox.showerror("Error", f"Failed to launch login:\n{str(e)}")
            sys.exit(1)
    else:
        print("🟢 [DEBUG] Showing intro screen")  # DEBUG
        intro_root = tk.Tk()
        try:
            intro_root.iconbitmap('assets/img/cashier.ico')
        except:
            pass
        print("🟢 [DEBUG] Creating IntroductionScreen instance")  # DEBUG
        intro = IntroductionScreen(intro_root)
        print("🟢 [DEBUG] Starting mainloop")  # DEBUG
        intro_root.mainloop()
        print("🟢 [DEBUG] mainloop ended")  # DEBUG