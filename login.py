import tkinter as tk
from tkinter import messagebox
from datetime import datetime
import random
import time
import subprocess
import os
import sys
import math
from db import validate_login

try:
    from dashboard_admin import Dashboard as AdminDashboard
except ImportError:
    AdminDashboard = None

try:
    from dashboard_pegawai import DashboardKasir
except ImportError:
    DashboardKasir = None

class FloatingParticles:
    def __init__(self, canvas, parent):
        self.canvas = canvas
        self.parent = parent
        self.particles = []
        self.animation_running = True
        
        self.particle_count = 80
        self.update_dimensions()
        
        self.parent.bind('<Configure>', self.on_resize)
        
        self.create_particles()
        
        self.animate()
    
    def update_dimensions(self):
        self.width = self.parent.winfo_width()
        self.height = self.parent.winfo_height()
        
        if self.width < 100:
            self.width = 1000
        if self.height < 100:
            self.height = 700
        
        self.canvas.config(width=self.width, height=self.height)
        self.canvas.place(x=0, y=0, width=self.width, height=self.height)
    
    def on_resize(self, event):
        if event.widget == self.parent:
            old_width = self.width
            old_height = self.height
            self.update_dimensions()
            
            for particle in self.particles:
                particle['x'] = (particle['x'] / old_width) * self.width if old_width > 0 else particle['x']
                particle['y'] = (particle['y'] / old_height) * self.height if old_height > 0 else particle['y']
                
                if particle['x'] > self.width - particle['size']:
                    particle['x'] = self.width - particle['size']
                if particle['y'] > self.height - particle['size']:
                    particle['y'] = self.height - particle['size']
                if particle['x'] < 0:
                    particle['x'] = 0
                if particle['y'] < 0:
                    particle['y'] = 0
                
                try:
                    self.canvas.coords(particle['id'], particle['x'], particle['y'],
                                      particle['x'] + particle['size'], particle['y'] + particle['size'])
                except:
                    pass
    
    def create_particles(self):
        self.particles = []
        for _ in range(self.particle_count):
            x = random.randint(0, max(100, self.width))
            y = random.randint(0, max(100, self.height))
            size = random.randint(3, 7)
            colors = ['#FFB347', '#FF8C42', '#FFA559', '#FFD966', '#FFC857', '#FF6F3C']
            color = random.choice(colors)
            particle = self.canvas.create_oval(x, y, x+size, y+size, fill=color, outline='')
            self.particles.append({
                'id': particle,
                'x': x,
                'y': y,
                'dx': random.uniform(-0.8, 0.8),
                'dy': random.uniform(-0.8, 0.8),
                'size': size,
                'color': color
            })
    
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
            new_x = particle['x'] + particle['dx']
            new_y = particle['y'] + particle['dy']
            
            if new_x < 0 or new_x > self.width - particle['size']:
                particle['dx'] = -particle['dx']
                new_x = particle['x'] + particle['dx']
            if new_y < 0 or new_y > self.height - particle['size']:
                particle['dy'] = -particle['dy']
                new_y = particle['y'] + particle['dy']
            
            particle['x'] = new_x
            particle['y'] = new_y
            
            try:
                self.canvas.coords(particle['id'], new_x, new_y, 
                                  new_x + particle['size'], new_y + particle['size'])
            except:
                pass
        
        if self.animation_running:
            self.canvas.after(40, self.animate)
    
    def stop(self):
        self.animation_running = False

class Login:
    def __init__(self, root):
        self.root = root
        self.root.title("Login")
        
        window_width = 1000
        window_height = 700
        
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        
        x_position = (screen_width - window_width) // 2
        y_position = (screen_height - window_height) // 2
        
        self.root.geometry(f"{window_width}x{window_height}+{x_position}+{y_position}")
        self.root.configure(bg='#0A0F1E')
        self.root.minsize(800, 600)
        
        self.root.bind('<F11>', self.toggle_fullscreen)
        self.is_fullscreen = False
        
        self.bg_canvas = tk.Canvas(self.root, bg='#0A0F1E', highlightthickness=0)
        self.bg_canvas.place(x=0, y=0, width=window_width, height=window_height)
        
        self.particles = FloatingParticles(self.bg_canvas, self.root)
        
        self.container = tk.Frame(self.root, bg='#1E293B', bd=0, 
                                  highlightthickness=2, 
                                  highlightbackground='#FF8C42')
        self.container.place(relx=0.5, rely=0.5, anchor='center', width=550, height=580)
        
        self.create_ui_elements()
        
        self.slide_in()
        
        self.admin_user.bind('<Return>', lambda e: self.admin_pass.focus())
        self.admin_pass.bind('<Return>', lambda e: self.login_role("admin"))

        self.pegawai_user.bind('<Return>', lambda e: self.pegawai_pass.focus())
        self.pegawai_pass.bind('<Return>', lambda e: self.login_role("pegawai"))
            
    def toggle_dropdown(self, frame):
        self.admin_content.pack_forget()
        self.pegawai_content.pack_forget()
        
        frame.pack(fill='x')

    def create_ui_elements(self):
        self.admin_box = tk.Frame(self.container, bg='#1E293B', bd=1, relief='solid')
        self.admin_box.pack(pady=10, padx=40, fill='x')

        self.admin_header = tk.Label(self.admin_box, text="Login sebagai Admin",
                                 bg='#334155', fg='white',
                                 font=("Arial", 12, "bold"), cursor="hand2")
        self.admin_header.pack(fill='x', ipady=8)
        self.admin_header.bind("<Button-1>", lambda e: self.toggle_dropdown(self.admin_content))

        self.admin_content = tk.Frame(self.admin_box, bg='#1E293B')
        self.admin_content.pack(fill='x')
        self.admin_content.pack_forget()

        tk.Label(self.admin_content, text="USERNAME",
                bg='#1E293B', fg='#94A3B8',
                font=("Arial", 10, "bold")).pack(anchor='w', padx=10)

        self.admin_user = tk.Entry(self.admin_content, font=("Arial", 12),
                                bg='#0F172A', fg='#00c6ff',
                                insertbackground='#00c6ff')
        self.admin_user.pack(pady=5, padx=10, fill='x', ipady=8)

        tk.Label(self.admin_content, text="PASSWORD",
                bg='#1E293B', fg='#94A3B8',
                font=("Arial", 10, "bold")).pack(anchor='w', padx=10)

        self.admin_pass = tk.Entry(self.admin_content, show="*", font=("Arial", 12),
                                bg='#0F172A', fg='#00c6ff',
                                insertbackground='#00c6ff')
        self.admin_pass.pack(pady=5, padx=10, fill='x', ipady=8)

        self.admin_btn = tk.Button(self.admin_content, text="Masuk",
                                bg='#0072ff', fg='white',
                                font=("Arial", 12, "bold"),
                                command=lambda: self.login_role("admin"))
        self.admin_btn.pack(pady=10, padx=10, fill='x')

        self.pegawai_box = tk.Frame(self.container, bg='#1E293B', bd=1, relief='solid')
        self.pegawai_box.pack(pady=10, padx=40, fill='x')

        self.pegawai_header = tk.Label(self.pegawai_box, text="Login sebagai Pegawai",
                                    bg='#334155', fg='white',
                                    font=("Arial", 12, "bold"), cursor="hand2")
        self.pegawai_header.pack(fill='x', ipady=8)
        self.pegawai_header.bind("<Button-1>", lambda e: self.toggle_dropdown(self.pegawai_content))

        self.pegawai_content = tk.Frame(self.pegawai_box, bg='#1E293B')
        self.pegawai_content.pack(fill='x')
        self.pegawai_content.pack_forget()

        tk.Label(self.pegawai_content, text="USERNAME",
                bg='#1E293B', fg='#FCD34D',
                font=("Arial", 10, "bold")).pack(anchor='w', padx=10)

        self.pegawai_user = tk.Entry(self.pegawai_content, font=("Arial", 12),
                                    bg='#1A0F05', fg='#ff7a18',
                                    insertbackground='#ff7a18')
        self.pegawai_user.pack(pady=5, padx=10, fill='x', ipady=8)

        tk.Label(self.pegawai_content, text="PASSWORD",
                bg='#1E293B', fg='#FCD34D',
                font=("Arial", 10, "bold")).pack(anchor='w', padx=10)

        self.pegawai_pass = tk.Entry(self.pegawai_content, show="*", font=("Arial", 12),
                                    bg='#1A0F05', fg='#ff7a18',
                                    insertbackground='#ff7a18')
        self.pegawai_pass.pack(pady=5, padx=10, fill='x', ipady=8)

        self.pegawai_btn = tk.Button(self.pegawai_content, text="Masuk",
                                    bg='#ff7a18', fg='black',
                                    font=("Arial", 12, "bold"),
                                    command=lambda: self.login_role("pegawai"))
        self.pegawai_btn.pack(pady=10, padx=10, fill='x')
        
        self.status_label = tk.Label(self.container, text="",
                                    bg='#0f2027', fg='#ffd700',
                                    font=("Arial", 10, "bold"))
        self.status_label.pack(pady=10, padx=10)
    
    def pulse_title(self):
        """Lightweight title pulse animation"""
        sizes = [70, 75, 70, 75, 70]
        index = 0
        self.pulse_id = None
        
        def pulse():
            nonlocal index
            try:
                if not self.root.winfo_exists():
                    return
                if not hasattr(self, 'title_label') or not self.title_label.winfo_exists():
                    return
            except:
                return
            
            self.title_label.config(font=("Arial", sizes[index % len(sizes)]))
            index += 1
            self.pulse_id = self.root.after(800, pulse)
        
        pulse()
    
    def toggle_fullscreen(self, event=None):
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes('-fullscreen', self.is_fullscreen)
        self.root.after(100, lambda: self.particles.update_dimensions())
    
    def slide_in(self):
        """Smooth slide-in animation"""
        self.container.place(relx=0.5, rely=2.0, anchor='center')
        self.animation_ids = []
        
        def animate(step=0):
            try:
                if not self.root.winfo_exists():
                    return
            except:
                return
            
            if step <= 25:
                y_pos = 2.0 - (step / 25)
                self.container.place(relx=0.5, rely=y_pos, anchor='center')
                anim_id = self.root.after(15, lambda: animate(step + 1))
                self.animation_ids.append(anim_id)
            else:
                self.container.place(relx=0.5, rely=0.5, anchor='center')
        
        animate()
    
    def login_role(self, role):
        if role == "admin":
            username = self.admin_user.get()
            password = self.admin_pass.get()
        else:
            username = self.pegawai_user.get()
            password = self.pegawai_pass.get()

        user = validate_login(username, password)

        if user:
            user_role = user["role"].strip().lower()
            user_id = user["id_user"]

            if user_role != role:
                messagebox.showerror("Error", "Role tidak sesuai!")
                return

            self.status_label.config(
                text=f"Role: {user_role.upper()}",
                fg="#00ff00"
            )

            messagebox.showinfo("Success", f"Selamat Datang, {username}!")

            self.root.after(
                500,
                lambda: self.open_dashboard(user_role, user_id, username)
            )
        else:
            messagebox.showerror("Error", "Username atau password salah!")
            
    def open_dashboard(self, role, user_id=None, username=None):
        if hasattr(self, 'pulse_id') and self.pulse_id:
            try:
                self.root.after_cancel(self.pulse_id)
            except:
                pass

        if hasattr(self, 'animation_ids'):
            for anim_id in self.animation_ids:
                try:
                    self.root.after_cancel(anim_id)
                except:
                    pass

        try:
            self.particles.stop()
        except:
            pass

        try:
            self.root.withdraw()
            self.root.update()
        except:
            pass

        role = role.strip().lower()

        try:
            dashboard_root = tk.Tk()
            dashboard_root.withdraw()  # Hide window until Dashboard is ready
            
            try:
                dashboard_root.iconbitmap('assets/img/cashier.ico')
            except:
                pass
            
            if role == 'admin':
                if AdminDashboard:
                    app = AdminDashboard(dashboard_root, user_id, username)
                else:
                    base_path = os.path.dirname(os.path.abspath(__file__))
                    dashboard_file = os.path.join(base_path, "dashboard_admin.py")
                    if os.path.exists(dashboard_file):
                        user_id_str = str(user_id) if user_id else "None"
                        username_str = str(username) if username else "User"
                        subprocess.Popen(
                            [sys.executable, dashboard_file, user_id_str, username_str],
                            cwd=base_path,
                            creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == 'win32' else 0
                        )
                    else:
                        messagebox.showerror("Error", "Admin Dashboard module not found!")
                        self.root.deiconify()
                        return
                        
            elif role == 'pegawai':
                if DashboardKasir:
                    app = DashboardKasir(dashboard_root, user_id, username)
                else:
                    base_path = os.path.dirname(os.path.abspath(__file__))
                    dashboard_file = os.path.join(base_path, "dashboard_pegawai.py")
                    if os.path.exists(dashboard_file):
                        user_id_str = str(user_id) if user_id else "None"
                        username_str = str(username) if username else "User"
                        subprocess.Popen(
                            [sys.executable, dashboard_file, user_id_str, username_str],
                            cwd=base_path,
                            creationflags=subprocess.CREATE_NEW_CONSOLE if sys.platform == 'win32' else 0
                        )
                    else:
                        messagebox.showerror("Error", "Cashier Dashboard module not found!")
                        self.root.deiconify()
                        return
            else:
                messagebox.showerror("Error", f"Role tidak dikenali: {role}")
                self.root.deiconify()
                return

            print(f"✅ Launched {role.upper()} Dashboard")
            
            self.root.after(500, self.close_login_window)

        except Exception as e:
            print(f"Error launching dashboard: {e}")
            messagebox.showerror("Error", f"Gagal membuka dashboard:\n{str(e)}")
            self.root.deiconify()  # Show window again

    def close_login_window(self):
        """Close login window safely"""
        try:
            self.root.destroy()
        except:
            sys.exit(0)


def run():
    """Run the login application"""
    root = tk.Tk()
    try:
        root.iconbitmap('assets/img/cashier.ico')
    except:
        pass
    app = Login(root)
    root.mainloop()


if __name__ == '__main__':
    run()