import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, timedelta
import csv
import sys
import subprocess
import os
import time
from dateutil.relativedelta import relativedelta
from db import connect_db
from mysql.connector import Error
from audio_utils import AudioPlayer

try:
    from login import run as run_login
except ImportError:
    run_login = None


def hash_password(password):
    """Hash password menggunakan bcrypt (return string agar aman disimpan di MySQL)"""
    import bcrypt
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode('utf-8')


def get_dashboard_data():
    conn = None
    try:
        conn = connect_db()
        if not conn:
            return 0, 0, 0, 0
            
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM barang")
        produk = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM user")
        user = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM transaksi_penjualan")
        transaksi = cursor.fetchone()[0]

        cursor.execute("SELECT IFNULL(SUM(total_harga),0) FROM transaksi_penjualan")
        pendapatan = cursor.fetchone()[0]

        return produk, user, transaksi, pendapatan

    except Error as e:
        print(f"Error fetching dashboard data: {e}")
        return 0, 0, 0, 0
    
    finally:
        if conn:
            conn.close()
            
def get_weekly_data():
    """Fetch weekly sales data"""
    try:
        conn = connect_db()
        if not conn:
            return [0] * 7
            
        cursor = conn.cursor()
        today = datetime.now()
        values = []

        for i in range(7):
            day = today - timedelta(days=6 - i)
            date_str = day.strftime("%Y-%m-%d")
            
            query = """
                SELECT IFNULL(SUM(total_harga),0) 
                FROM transaksi_penjualan 
                WHERE DATE(tanggal_transaksi) = %s
            """
            cursor.execute(query, (date_str,))
            val = cursor.fetchone()[0]
            values.append(val)

        conn.close()
        return values
    except Error as e:
        print(f"Error fetching weekly data: {e}")
        return [10, 20, 30, 40, 50, 60, 70]

def get_monthly_data():
    """Fetch monthly sales data for the last 6 months"""
    try:
        conn = connect_db()
        if not conn:
            return [0] * 6
            
        cursor = conn.cursor()
        today = datetime.now()
        values = []
        
        for i in range(5, -1, -1):
            month = today - relativedelta(months=i)
            month_start = month.replace(day=1)
            month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            
            query = """
                SELECT IFNULL(SUM(total_harga),0) 
                FROM transaksi_penjualan 
                WHERE DATE(tanggal_transaksi) BETWEEN %s AND %s
            """
            cursor.execute(query, (month_start.strftime("%Y-%m-%d"), 
                                 month_end.strftime("%Y-%m-%d")))
            val = cursor.fetchone()[0]
            values.append(val)
            
        conn.close()
        return values
    except Error as e:
        print(f"Error fetching monthly data: {e}")
        return [100, 150, 200, 180, 220, 250]


class Dashboard:
    def __init__(self, root, user_id=None, username=None):
        self.root = root
        self.root.title("Dashboard Admin - Point of Sale System")
        self.root.geometry("1200x700")
        self.root.configure(bg="#0f2027")
        self.root.minsize(900, 600)  # Set minimum window size
        
        self.current_view = "weekly"
        if user_id is None:
            raise ValueError("User ID harus ada (login required)")
        self.current_user_id = user_id
        self.current_username = username if username else "Admin"
        
        self.auto_refresh_var = tk.BooleanVar(value=True)
        self.chart_animation_var = tk.BooleanVar(value=True)
        
        self.card_labels = []
        
        self.chart_values = []
        
        # F11 Fullscreen mode
        self.is_fullscreen = False
        self.root.bind('<F11>', self.toggle_fullscreen)
        
        self.setup_ui()
        
        self.root.bind('<Configure>', self.on_window_resize)
        
        self.refresh_all_data()
        
        self.update_clock()
        
        self.auto_refresh()
        
        self.root.update()
        self.root.update_idletasks()  # Ensure all pending rendering events are processed
        
        self.root.deiconify()
        self.root.lift()  # Bring window to front
        self.root.focus()  # Set focus to window
        
        self.root.report_callback_exception = self.handle_tk_exception

    def setup_ui(self):
        """Setup all UI components"""
        self.topbar = tk.Frame(self.root, bg="#ff5f6d", height=60)
        self.topbar.pack(fill="x")
        self.topbar.pack_propagate(False)

        title_frame = tk.Frame(self.topbar, bg="#ff5f6d")
        title_frame.pack(side="left", padx=20)
        
        self.title_icon = tk.Label(title_frame, text="💵",
                                   bg="#ff5f6d", fg="white",
                                   font=("Segoe UI", 16))
        self.title_icon.pack(side="left")
        
        self.title_text = tk.Label(title_frame, text="Aplikasi Kasir",
                                   bg="#ff5f6d", fg="white",
                                   font=("Segoe UI", 14, "bold"))
        self.title_text.pack(side="left", padx=5)

        user_frame = tk.Frame(self.topbar, bg="#ff5f6d")
        user_frame.pack(side="right", padx=20)
        
        self.user_label = tk.Label(user_frame, text=f"👤 {self.current_username}",
                                   bg="#ff5f6d", fg="white",
                                   font=("Segoe UI", 10))
        self.user_label.pack(side="right", padx=10)

        self.refresh_btn = tk.Button(self.topbar, text="🔄 Refresh", 
                                     command=self.refresh_all_data,
                                     bg="#ff5f6d", fg="white",
                                     font=("Segoe UI", 10, "bold"),
                                     relief="flat", cursor="hand2")
        self.refresh_btn.pack(side="right", padx=10)

        self.clock = tk.Label(self.topbar, bg="#ff5f6d", fg="white",
                             font=("Segoe UI", 11, "bold"))
        self.clock.pack(side="right", padx=20)

        self.body = tk.Frame(self.root, bg="#0f2027")
        self.body.pack(fill="both", expand=True)

        self.sidebar_width = 250
        self.sidebar = tk.Frame(self.body, bg="#111", width=self.sidebar_width)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        
        self.setup_sidebar()

        self.main_content = tk.Frame(self.body, bg="#0f2027")
        self.main_content.pack(side="right", fill="both", expand=True, padx=20, pady=20)
        
        self.show_dashboard()

    def setup_sidebar(self):
        """Setup sidebar navigation with all menus"""
        logo_frame = tk.Frame(self.sidebar, bg="#111", height=100)
        logo_frame.pack(fill="x", pady=20)
        logo_frame.pack_propagate(False)
        
        self.logo_text = tk.Label(logo_frame, text="",
                                  bg="#111", fg="#00c6ff",
                                  font=("Segoe UI", 14, "bold"))
        self.logo_text.pack()
        
        self.logo_sub = tk.Label(logo_frame, text="",
                                 bg="#111", fg="#666",
                                 font=("Segoe UI", 9))
        self.logo_sub.pack()

        nav_items = [
            ("🏠 Dashboard", self.show_dashboard),
            ("📈 Laporan", self.show_report),
            ("📦 Produk/Barang", self.show_products),
            ("👥 User/Staff", self.show_users),
            ("⚙️ Settings", self.show_settings),
            ("🚪 Logout", self.logout)
        ]
        
        self.nav_buttons = []
        for text, command in nav_items:
            btn = tk.Label(self.sidebar, text=text, fg="white", bg="#111",
                          padx=15, pady=12, anchor="w", cursor="hand2",
                          font=("Segoe UI", 10))
            btn.pack(fill="x")
            btn.bind("<Button-1>", lambda e, cmd=command: cmd())
            btn.bind("<Enter>", lambda e, b=btn: b.config(bg="#00c6ff", fg="white"))
            btn.bind("<Leave>", lambda e, b=btn: b.config(bg="#111", fg="white"))
            self.nav_buttons.append(btn)

    def on_window_resize(self, event):
        """Handle window resize events"""
        if event.widget == self.root:
            width = event.width
            
            if width < 1000:
                self.title_icon.config(font=("Segoe UI", 12))
                self.title_text.config(font=("Segoe UI", 10, "bold"))
                self.logo_text.config(font=("Segoe UI", 10, "bold"))
                self.logo_sub.config(font=("Segoe UI", 7))
            else:
                self.title_icon.config(font=("Segoe UI", 16))
                self.title_text.config(font=("Segoe UI", 14, "bold"))
                self.logo_text.config(font=("Segoe UI", 14, "bold"))
                self.logo_sub.config(font=("Segoe UI", 9))
            
            if hasattr(self, 'canvas') and self.canvas.winfo_exists():
                self.draw_bar_chart()

    def clear_main_content(self):
        """Clear ALL widgets in main_content - comprehensive cleanup"""
        children = list(self.main_content.winfo_children())
        
        for widget in children:
            try:
                widget.pack_forget()
            except:
                pass
            
            try:
                widget.grid_forget()
            except:
                pass
            
            try:
                widget.destroy()
            except:
                pass
        
        if hasattr(self, 'product_tree'):
            try:
                if self.product_tree.winfo_exists():
                    self.product_tree.destroy()
            except:
                pass
            self.product_tree = None
        
        if hasattr(self, 'user_tree'):
            try:
                if self.user_tree.winfo_exists():
                    self.user_tree.destroy()
            except:
                pass
            self.user_tree = None
        
        if hasattr(self, 'report_tree'):
            try:
                if self.report_tree.winfo_exists():
                    self.report_tree.destroy()
            except:
                pass
            self.report_tree = None
        
        for i in range(100):
            try:
                self.main_content.grid_rowconfigure(i, weight=0)
                self.main_content.grid_columnconfigure(i, weight=0)
            except:
                pass
        
        self.main_content.update_idletasks()

    
    def show_dashboard(self):
        """Display dashboard view"""
        self.clear_main_content()
        
        self.cards_frame = tk.Frame(self.main_content, bg="#0f2027")
        self.cards_frame.pack(fill="x", pady=10)
        
        for i in range(4):
            self.cards_frame.grid_columnconfigure(i, weight=1)
        
        self.setup_chart_section()
        
        self.refresh_all_data()
        
        self.main_content.update_idletasks()
    
    def setup_chart_section(self):
        """Setup chart display section"""
        self.chart_frame = tk.Frame(self.main_content, bg="#0f2027")
        self.chart_frame.pack(pady=20, fill="both", expand=True)

        chart_header = tk.Frame(self.chart_frame, bg="#0f2027")
        chart_header.pack(fill="x", pady=10)
        
        self.chart_title = tk.Label(chart_header, text="📊 Analisis Penjualan",
                                    bg="#0f2027", fg="white",
                                    font=("Segoe UI", 12, "bold"))
        self.chart_title.pack(side="left")
        
        toggle_frame = tk.Frame(chart_header, bg="#0f2027")
        toggle_frame.pack(side="right")
        
        self.weekly_btn = tk.Button(toggle_frame, text="Mingguan", 
                                    command=lambda: self.toggle_chart_view("weekly"),
                                    bg="#00c6ff", fg="white",
                                    font=("Segoe UI", 9, "bold"),
                                    relief="flat", cursor="hand2")
        self.weekly_btn.pack(side="left", padx=5)
        
        self.monthly_btn = tk.Button(toggle_frame, text="Bulanan",
                                     command=lambda: self.toggle_chart_view("monthly"),
                                     bg="#203a43", fg="white",
                                     font=("Segoe UI", 9, "bold"),
                                     relief="flat", cursor="hand2")
        self.monthly_btn.pack(side="left", padx=5)

        self.canvas = tk.Canvas(self.chart_frame, bg="#0f2027", highlightthickness=0)
        self.canvas.pack(pady=10, fill="both", expand=True)
    
    def toggle_chart_view(self, view):
        """Toggle between weekly and monthly chart view"""
        self.current_view = view
        
        if view == "weekly":
            self.weekly_btn.config(bg="#00c6ff")
            self.monthly_btn.config(bg="#203a43")
            self.chart_values = get_weekly_data()
        else:
            self.weekly_btn.config(bg="#203a43")
            self.monthly_btn.config(bg="#00c6ff")
            self.chart_values = get_monthly_data()
        
        self.draw_bar_chart()
    
    def draw_bar_chart(self):
        """Draw bar chart with responsive sizing"""
        self.canvas.delete("all")
        
        if not self.chart_values or sum(self.chart_values) == 0:
            self.canvas.create_text(self.canvas.winfo_width()//2, 
                                   self.canvas.winfo_height()//2, 
                                   text="Tidak ada data untuk ditampilkan",
                                   fill="white", font=("Segoe UI", 12))
            return
        
        canvas_width = max(self.canvas.winfo_width(), 400)
        canvas_height = max(self.canvas.winfo_height(), 200)
        
        left_margin = 60
        right_margin = 40
        bottom_margin = 50
        top_margin = 30
        
        chart_width = canvas_width - left_margin - right_margin
        chart_height = canvas_height - top_margin - bottom_margin
        
        if chart_width <= 0 or chart_height <= 0:
            return
        
        bar_count = len(self.chart_values)
        bar_width = max(30, (chart_width // bar_count) - 10)
        spacing = (chart_width - (bar_width * bar_count)) // (bar_count - 1) if bar_count > 1 else 0
        
        max_value = max(self.chart_values)
        
        for i, val in enumerate(self.chart_values):
            height = (val / max_value) * chart_height if max_value > 0 else 0
            height = max(height, 5)
            
            x1 = left_margin + i * (bar_width + spacing)
            y1 = canvas_height - bottom_margin - height
            x2 = x1 + bar_width
            y2 = canvas_height - bottom_margin
            
            self.canvas.create_rectangle(x1, y1, x2, y2, fill="#00c6ff", outline="", width=0)
            
            font_size = max(7, min(10, bar_width // 5))
            self.canvas.create_text(x1 + bar_width/2, y1 - 5, 
                                   text=f"Rp {val:,.0f}", fill="white", 
                                   font=("Segoe UI", font_size))
            
            if self.current_view == "weekly":
                today = datetime.now()
                day = today - timedelta(days=6-i)
                label = day.strftime("%a")
            else:
                today = datetime.now()
                month = today - relativedelta(months=5-i)
                label = month.strftime("%b")
            
            self.canvas.create_text(x1 + bar_width/2, y2 + 15, 
                                   text=label, fill="white", 
                                   font=("Segoe UI", font_size))
    
    def create_cards(self, data):
        """Create responsive statistics cards"""
        for widget in self.cards_frame.winfo_children():
            widget.destroy()
        
        titles = ["Produk", "User/Staff", "Transaksi", "Pendapatan"]
        icons = ["📦", "👥", "🛒", "💰"]
        colors = ["#00c6ff", "#00e676", "#ff5f6d", "#ffd700"]
        
        for i, (title, icon, color) in enumerate(zip(titles, icons, colors)):
            card = tk.Frame(self.cards_frame, bg="#203a43", relief="raised", bd=1)
            card.grid(row=0, column=i, padx=10, sticky="nsew")
            
            icon_font_size = max(20, min(30, self.root.winfo_width() // 40))
            title_font_size = max(9, min(12, self.root.winfo_width() // 100))
            value_font_size = max(14, min(20, self.root.winfo_width() // 60))
            
            tk.Label(card, text=icon, bg="#203a43", fg=color, 
                    font=("Segoe UI", icon_font_size)).pack(pady=(10, 0))
            tk.Label(card, text=title, bg="#203a43", fg="white",
                    font=("Segoe UI", title_font_size)).pack(pady=(5, 0))
            
            value_label = tk.Label(card, text="0", bg="#203a43", fg=color,
                                  font=("Segoe UI", value_font_size, "bold"))
            value_label.pack(pady=(5, 10))
            
            if i == 3:
                formatted_value = f"Rp {data[i]:,.0f}"
                value_label.config(text=formatted_value)
            else:
                self.animate_number(value_label, data[i])
            
            card.bind("<Enter>", lambda e, c=card: c.config(bg="#2a4a5a"))
            card.bind("<Leave>", lambda e, c=card: c.config(bg="#203a43"))
    
    def animate_number(self, label, target):
        def step(count=0):
            if not label.winfo_exists():
                return
            if count <= target:
                label.config(text=str(count))
                label.after(10, step, count + max(1, target // 30))
        step()
    
    
    def show_report(self):
        """Display responsive report/laporan view"""
        self.clear_main_content()
        
        header = tk.Frame(self.main_content, bg="#0f2027")
        header.pack(fill="x", pady=(0, 20))
        
        header_font_size = max(14, min(22, self.root.winfo_width() // 60))
        tk.Label(header, text="📈 Laporan Penjualan", 
                bg="#0f2027", fg="white",
                font=("Segoe UI", header_font_size, "bold")).pack()
        
        filter_frame = tk.Frame(self.main_content, bg="#203a43", padx=20, pady=10)
        filter_frame.pack(fill="x", pady=10)
        
        filter_frame.columnconfigure(0, weight=0)
        filter_frame.columnconfigure(1, weight=1)
        
        tk.Label(filter_frame, text="Filter:", bg="#203a43", fg="white", 
                font=("Segoe UI", 10, "bold")).grid(row=0, column=0, padx=5)
        
        date_frame = tk.Frame(filter_frame, bg="#203a43")
        date_frame.grid(row=0, column=1, sticky="w")
        
        tk.Label(date_frame, text="Dari:", bg="#203a43", fg="white").pack(side="left", padx=5)
        self.from_date = tk.Entry(date_frame, width=12, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        self.from_date.pack(side="left", padx=5)
        self.from_date.insert(0, (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d"))
        
        tk.Label(date_frame, text="Sampai:", bg="#203a43", fg="white").pack(side="left", padx=5)
        self.to_date = tk.Entry(date_frame, width=12, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        self.to_date.pack(side="left", padx=5)
        self.to_date.insert(0, datetime.now().strftime("%Y-%m-%d"))
        
        tk.Button(date_frame, text="Tampilkan", command=self.load_report_data,
                 bg="#00c6ff", fg="white", cursor="hand2").pack(side="left", padx=5)
        
        tk.Button(date_frame, text="Export CSV", command=self.export_report_csv,
                 bg="#4caf50", fg="white", cursor="hand2").pack(side="left", padx=5)
        
        tree_container = tk.Frame(self.main_content)
        tree_container.pack(fill="both", expand=True, pady=10)

        self.report_tree = ttk.Treeview(
            tree_container,
            columns=("ID", "No Invoice", "Tanggal", "Total", "Bayar", "Kembali", "Kasir"),
            show="headings",
            height=15
        )

        self.report_tree.column("Total", anchor="e")
        self.report_tree.column("Bayar", anchor="e")
        self.report_tree.column("Kembali", anchor="e")

        self.report_tree.tag_configure('odd', background='#1a2a33', foreground='#e0e0e0')
        self.report_tree.tag_configure('even', background='#203a43', foreground='#e0e0e0')
        

        vsb = ttk.Scrollbar(tree_container, orient="vertical", command=self.report_tree.yview)
        hsb = ttk.Scrollbar(tree_container, orient="horizontal", command=self.report_tree.xview)

        self.report_tree.configure(
            yscrollcommand=vsb.set,
            xscrollcommand=hsb.set
        )

        self.report_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        tree_container.grid_rowconfigure(0, weight=1)
        tree_container.grid_columnconfigure(0, weight=1)
        
        self.report_tree.heading("ID", text="ID")
        self.report_tree.heading("No Invoice", text="No. Invoice")
        self.report_tree.heading("Tanggal", text="Tanggal")
        self.report_tree.heading("Total", text="Total Harga")
        self.report_tree.heading("Bayar", text="Bayar")
        self.report_tree.heading("Kembali", text="Kembali")
        self.report_tree.heading("Kasir", text="Kasir")
        
        for col in self.report_tree["columns"]:
            self.report_tree.column(col, width=100, minwidth=80)
        
        summary_frame = tk.Frame(self.main_content, bg="#203a43", padx=20, pady=10)
        summary_frame.pack(fill="x", pady=10)
        
        self.total_sales_label = tk.Label(summary_frame, text="Total Penjualan: Rp 0", 
                                         bg="#203a43", fg="#ffd700",
                                         font=("Segoe UI", 12, "bold"))
        self.total_sales_label.pack(side="left", padx=20)
        
        self.total_transactions_label = tk.Label(summary_frame, text="Total Transaksi: 0", 
                                                bg="#203a43", fg="#00c6ff",
                                                font=("Segoe UI", 12, "bold"))
        self.total_transactions_label.pack(side="left", padx=20)
        
        self.main_content.update_idletasks()
        
        self.load_report_data()
    
    def load_report_data(self):
        conn = None
        try:
            try:
                from_date = datetime.strptime(self.from_date.get(), "%Y-%m-%d")
                to_date = datetime.strptime(self.to_date.get(), "%Y-%m-%d")
            except:
                messagebox.showerror("Error", "Format tanggal salah (YYYY-MM-DD)")
                return

            if from_date > to_date:
                messagebox.showerror("Error", "Tanggal 'Dari' tidak boleh lebih besar dari 'Sampai'")
                return
            conn = connect_db()
            if not conn:
                return

            cursor = conn.cursor()
            
            query = """
                SELECT tp.id_transaksi, tp.no_invoice, tp.tanggal_transaksi, 
                       tp.total_harga, tp.bayar, tp.kembali, u.nama_lengkap as kasir
                FROM transaksi_penjualan tp
                LEFT JOIN user u ON tp.id_user = u.id_user
                WHERE DATE(tp.tanggal_transaksi) BETWEEN %s AND %s
                ORDER BY tp.tanggal_transaksi DESC
            """
            
            cursor.execute(query, (self.from_date.get(), self.to_date.get()))
            rows = cursor.fetchall()
            
            for item in self.report_tree.get_children():
                self.report_tree.delete(item)
            
            total_sales = 0

            for i, row in enumerate(rows):
                formatted_row = list(row)
                formatted_row[3] = f"Rp {row[3]:,.0f}"
                formatted_row[4] = f"Rp {row[4]:,.0f}"
                formatted_row[5] = f"Rp {row[5]:,.0f}"

                tag = 'even' if i % 2 == 0 else 'odd'

                self.report_tree.insert(
                    "",
                    "end",
                    values=formatted_row,
                    tags=(tag,)
                )

                total_sales += row[3]

            self.total_sales_label.config(text=f"Total Penjualan: Rp {total_sales:,.0f}")
            self.total_transactions_label.config(text=f"Total Transaksi: {len(rows)}")

        except Error as e:
            messagebox.showerror("Error", f"Gagal memuat laporan: {e}")

        finally:
            if conn:
                conn.close()
    
    def export_report_csv(self):
        """Export report to CSV file"""
        filename = filedialog.asksaveasfilename(defaultextension=".csv", 
                                                filetypes=[("CSV files", "*.csv")])
        if filename:
            try:
                with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                    writer = csv.writer(csvfile)
                    writer.writerow(["ID Transaksi", "No. Invoice", "Tanggal", "Total Harga", "Bayar", "Kembali", "Kasir"])
                    
                    for item in self.report_tree.get_children():
                        values = self.report_tree.item(item)['values']
                        writer.writerow(values)
                
                messagebox.showinfo("Sukses", f"Laporan berhasil diekspor ke {filename}")
                AudioPlayer.play_success()
            except Exception as e:
                messagebox.showerror("Error", f"Gagal ekspor: {e}")
                AudioPlayer.play_failed()
    
    
    def safe_close_dialog(self, dialog):
        """Safely close a dialog and release grab"""
        try:
            if dialog and dialog.winfo_exists():
                dialog.grab_release()
                dialog.destroy()
        except:
            pass
    
    def handle_tk_exception(self, exc, val, tb):
        """Handle uncaught Tkinter exceptions"""
        import traceback
        print(f"Uncaught exception: {exc}")
        traceback.print_exception(exc, val, tb)
        if "invalid command name" not in str(exc):
            messagebox.showerror("Error", f"Terjadi kesalahan: {val}")
    
    def toggle_fullscreen(self, event=None):
        """Toggle fullscreen mode with F11 key"""
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes('-fullscreen', self.is_fullscreen)
    
    def show_products(self):
        """Display responsive products/barang view"""
        self.clear_main_content()
        
        self.main_content.grid_rowconfigure(0, weight=0)
        self.main_content.grid_rowconfigure(1, weight=0)
        self.main_content.grid_rowconfigure(2, weight=1)
        self.main_content.grid_columnconfigure(0, weight=1)
        
        header = tk.Frame(self.main_content, bg="#0f2027")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        
        header_font_size = max(14, min(22, self.root.winfo_width() // 60))
        tk.Label(header, text="📦 Manajemen Produk/Barang", 
                bg="#0f2027", fg="white",
                font=("Segoe UI", header_font_size, "bold")).pack()
        
        btn_frame = tk.Frame(self.main_content, bg="#0f2027")
        btn_frame.grid(row=1, column=0, sticky="ew", pady=10)
        
        buttons = [
            ("➕ Tambah Produk", self.add_product, "#4caf50"),
            ("✏️ Edit Produk", self.edit_product, "#2196f3"),
            ("🗑️ Hapus Produk", self.delete_product, "#f44336"),
            ("🔄 Refresh", self.load_products, "#00c6ff")
        ]
        
        for i, (text, command, color) in enumerate(buttons):
            btn = tk.Button(btn_frame, text=text, command=command,
                           bg=color, fg="white", font=("Segoe UI", 10, "bold"),
                           cursor="hand2", padx=20, pady=5)
            btn.pack(side="left", padx=5)
        
        search_frame = tk.Frame(self.main_content, bg="#0f2027")
        search_frame.grid(row=2, column=0, sticky="ew", pady=10)
        
        tk.Label(search_frame, text="Cari:", bg="#0f2027", fg="white").pack(side="left", padx=5)
        self.search_entry = tk.Entry(search_frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        self.search_entry.pack(side="left", padx=5)
        tk.Button(search_frame, text="🔍 Search", command=self.search_products,
                 bg="#ff9800", fg="white", cursor="hand2").pack(side="left", padx=5)
        
        tree_frame = tk.Frame(self.main_content)
        tree_frame.grid(row=3, column=0, sticky="nsew", pady=10)
        self.main_content.grid_rowconfigure(3, weight=1)
        
        self.product_tree = ttk.Treeview(tree_frame, 
                                         columns=("ID", "Nama", "Harga Beli", "Harga Jual", "Stok", "Satuan"), 
                                         show="headings", height=15)
        
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.product_tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.product_tree.xview)
        self.product_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        
        self.product_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        
        self.product_tree.heading("ID", text="ID")
        self.product_tree.heading("Nama", text="Nama Barang")
        self.product_tree.heading("Harga Beli", text="Harga Beli")
        self.product_tree.heading("Harga Jual", text="Harga Jual")
        self.product_tree.heading("Stok", text="Stok")
        self.product_tree.heading("Satuan", text="Satuan")
        
        for col in self.product_tree["columns"]:
            self.product_tree.column(col, width=100, minwidth=80)
        
        self.main_content.update_idletasks()
        
        self.load_products()
    
    def load_products(self):
        """Load products from database"""
        try:
            conn = connect_db()
            if not conn:
                return
            
            cursor = conn.cursor()
            cursor.execute("SELECT id_barang, nama_barang, harga_beli, harga, stok, satuan FROM barang ORDER BY id_barang DESC")
            rows = cursor.fetchall()
            
            for item in self.product_tree.get_children():
                self.product_tree.delete(item)
            
            for row in rows:
                formatted_row = list(row)
                formatted_row[2] = f"Rp {row[2]:,.0f}"
                formatted_row[3] = f"Rp {row[3]:,.0f}"
                self.product_tree.insert("", "end", values=formatted_row)
            
            conn.close()
            
        except Error as e:
            messagebox.showerror("Error", f"Gagal memuat produk: {e}")
    
    def search_products(self):
        """Search products by name"""
        keyword = self.search_entry.get()
        if not keyword:
            self.load_products()
            return
        
        try:
            conn = connect_db()
            if not conn:
                return
            
            cursor = conn.cursor()
            query = """
                SELECT id_barang, nama_barang, harga_beli, harga, stok, satuan 
                FROM barang 
                WHERE nama_barang LIKE %s
                ORDER BY id_barang DESC
            """
            cursor.execute(query, (f"%{keyword}%",))
            rows = cursor.fetchall()
            
            for item in self.product_tree.get_children():
                self.product_tree.delete(item)
            
            for row in rows:
                formatted_row = list(row)
                formatted_row[2] = f"Rp {row[2]:,.0f}"
                formatted_row[3] = f"Rp {row[3]:,.0f}"
                self.product_tree.insert("", "end", values=formatted_row)
            
            conn.close()
            
        except Error as e:
            messagebox.showerror("Error", f"Gagal mencari produk: {e}")
    
    def add_product(self):
        """Add new product dialog (responsive)"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Tambah Produk")
        dialog.geometry("500x580")
        dialog.configure(bg="#0f2027")
        dialog.transient(self.root)
        dialog.grab_set()
        
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.safe_close_dialog(dialog))
        
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
        y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f'+{x}+{y}')
        
        tk.Label(dialog, text="Tambah Produk Baru", bg="#0f2027", fg="white",
                font=("Segoe UI", 14, "bold")).pack(pady=20)
        
        frame = tk.Frame(dialog, bg="#0f2027")
        frame.pack(pady=10, padx=20)
        
        for i in range(6):
            frame.grid_rowconfigure(i, weight=1)
        frame.grid_columnconfigure(1, weight=1)
        
        tk.Label(frame, text="Nama Barang:", bg="#0f2027", fg="white").grid(row=0, column=0, pady=5, padx=10, sticky="w")
        nama_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        nama_entry.grid(row=0, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Harga Beli:", bg="#0f2027", fg="white").grid(row=1, column=0, pady=5, padx=10, sticky="w")
        harga_beli_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        harga_beli_entry.grid(row=1, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Harga Jual:", bg="#0f2027", fg="white").grid(row=2, column=0, pady=5, padx=10, sticky="w")
        harga_jual_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        harga_jual_entry.grid(row=2, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Stok:", bg="#0f2027", fg="white").grid(row=3, column=0, pady=5, padx=10, sticky="w")
        stok_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        stok_entry.grid(row=3, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Satuan:", bg="#0f2027", fg="white").grid(row=4, column=0, pady=5, padx=10, sticky="w")
        satuan_combo = ttk.Combobox(frame, values=["pcs", "kg", "liter", "pack", "box"], width=27)
        satuan_combo.grid(row=4, column=1, pady=5, sticky="ew")
        satuan_combo.set("pcs")
        
        def save_product():
            if not nama_entry.get() or not harga_jual_entry.get():
                messagebox.showwarning("Peringatan", "Nama barang dan harga jual harus diisi!")
                return
            
            try:
                try:
                    harga_beli = float(harga_beli_entry.get()) if harga_beli_entry.get() else 0
                    harga_jual = float(harga_jual_entry.get())
                    stok = int(stok_entry.get()) if stok_entry.get() else 0
                except ValueError:
                    messagebox.showerror("Error", "Harga dan stok harus angka")
                    return
                
                conn = connect_db()
                if not conn:
                    return
                
                cursor = conn.cursor()
                query = """INSERT INTO barang (nama_barang, harga_beli, harga, stok, satuan, id_user_input) 
                          VALUES (%s, %s, %s, %s, %s, %s)"""
                cursor.execute(query, (nama_entry.get(), harga_beli, harga_jual, stok, satuan_combo.get(), self.current_user_id))
                conn.commit()
                conn.close()
                
                messagebox.showinfo("Sukses", "Produk berhasil ditambahkan")
                AudioPlayer.play_success()
                self.safe_close_dialog(dialog)
                self.load_products()
                
            except Error as e:
                messagebox.showerror("Error", f"Gagal menambah produk: {e}")
                AudioPlayer.play_failed()
        
        button_frame = tk.Frame(frame, bg="#0f2027")
        button_frame.grid(row=5, column=0, columnspan=2, pady=20)
        
        tk.Button(button_frame, text="Simpan", command=save_product,
                 bg="#4caf50", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
        
        tk.Button(button_frame, text="Batal", 
                 command=lambda: self.safe_close_dialog(dialog),
                 bg="#f44336", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
    
    def edit_product(self):
        """Edit selected product"""
        selected = self.product_tree.selection()
        if not selected:
            messagebox.showwarning("Peringatan", "Pilih produk yang akan diedit")
            return
        
        try:
            values = self.product_tree.item(selected[0])['values']
        except tk.TclError:
            messagebox.showwarning("Peringatan", "Item tidak valid")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Edit Produk")
        dialog.geometry("500x580")
        dialog.configure(bg="#0f2027")
        dialog.transient(self.root)
        dialog.grab_set()
        
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.safe_close_dialog(dialog))
        
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
        y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f'+{x}+{y}')
        
        tk.Label(dialog, text="Edit Produk", bg="#0f2027", fg="white",
                font=("Segoe UI", 14, "bold")).pack(pady=20)
        
        frame = tk.Frame(dialog, bg="#0f2027")
        frame.pack(pady=10, padx=20)
        
        for i in range(6):
            frame.grid_rowconfigure(i, weight=1)
        frame.grid_columnconfigure(1, weight=1)
        
        tk.Label(frame, text="Nama Barang:", bg="#0f2027", fg="white").grid(row=0, column=0, pady=5, padx=10, sticky="w")
        nama_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        nama_entry.grid(row=0, column=1, pady=5, sticky="ew")
        nama_entry.insert(0, values[1])
        
        tk.Label(frame, text="Harga Beli:", bg="#0f2027", fg="white").grid(row=1, column=0, pady=5, padx=10, sticky="w")
        harga_beli_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        harga_beli_entry.grid(row=1, column=1, pady=5, sticky="ew")
        harga_beli_entry.insert(0, values[2].replace("Rp ", "").replace(",", ""))
        
        tk.Label(frame, text="Harga Jual:", bg="#0f2027", fg="white").grid(row=2, column=0, pady=5, padx=10, sticky="w")
        harga_jual_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        harga_jual_entry.grid(row=2, column=1, pady=5, sticky="ew")
        harga_jual_entry.insert(0, values[3].replace("Rp ", "").replace(",", ""))
        
        tk.Label(frame, text="Stok:", bg="#0f2027", fg="white").grid(row=3, column=0, pady=5, padx=10, sticky="w")
        stok_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        stok_entry.grid(row=3, column=1, pady=5, sticky="ew")
        stok_entry.insert(0, values[4])
        
        tk.Label(frame, text="Satuan:", bg="#0f2027", fg="white").grid(row=4, column=0, pady=5, padx=10, sticky="w")
        satuan_combo = ttk.Combobox(frame, values=["pcs", "kg", "liter", "pack", "box"], width=27)
        satuan_combo.grid(row=4, column=1, pady=5, sticky="ew")
        satuan_combo.set(values[5] if len(values) > 5 else "pcs")
        
        def update_product():
            try:
                try:
                    harga_beli = float(harga_beli_entry.get()) if harga_beli_entry.get() else 0
                    harga_jual = float(harga_jual_entry.get())
                    stok = int(stok_entry.get()) if stok_entry.get() else 0
                except ValueError:
                    messagebox.showerror("Error", "Harga dan stok harus angka")
                    return
                
                conn = connect_db()
                if not conn:
                    return
                
                cursor = conn.cursor()
                query = """UPDATE barang SET nama_barang=%s, harga_beli=%s, harga=%s, stok=%s, satuan=%s 
                          WHERE id_barang=%s"""
                cursor.execute(query, (nama_entry.get(), harga_beli, harga_jual, stok, satuan_combo.get(), values[0]))
                conn.commit()
                conn.close()
                
                messagebox.showinfo("Sukses", "Produk berhasil diupdate")
                AudioPlayer.play_success()
                self.safe_close_dialog(dialog)
                self.load_products()
                
            except Error as e:
                messagebox.showerror("Error", f"Gagal update produk: {e}")
                AudioPlayer.play_failed()
        
        button_frame = tk.Frame(frame, bg="#0f2027")
        button_frame.grid(row=5, column=0, columnspan=2, pady=20)
        
        tk.Button(button_frame, text="Update", command=update_product,
                 bg="#2196f3", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
        
        tk.Button(button_frame, text="Batal", 
                 command=lambda: self.safe_close_dialog(dialog),
                 bg="#f44336", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
    
    def delete_product(self):
        """Delete selected product"""
        selected = self.product_tree.selection()
        if not selected:
            messagebox.showwarning("Peringatan", "Pilih produk yang akan dihapus")
            return
        
        if messagebox.askyesno("Konfirmasi", "Yakin ingin menghapus produk ini?"):
            try:
                values = self.product_tree.item(selected[0])['values']
                conn = connect_db()
                if not conn:
                    return
                
                cursor = conn.cursor()
                cursor.execute("DELETE FROM barang WHERE id_barang=%s", (values[0],))
                conn.commit()
                conn.close()
                
                messagebox.showinfo("Sukses", "Produk berhasil dihapus")
                AudioPlayer.play_success()
                self.load_products()
                
            except Error as e:
                messagebox.showerror("Error", f"Gagal hapus produk: {e}")
                AudioPlayer.play_failed()
    
    def show_users(self):
        self.clear_main_content()

        header = tk.Frame(self.main_content, bg="#0f2027")
        header.pack(fill="x", pady=(0, 20))

        tk.Label(header, text="👥 Manajemen User/Staff",
                bg="#0f2027", fg="white",
                font=("Segoe UI", 16, "bold")).pack()

        btn_frame = tk.Frame(self.main_content, bg="#0f2027")
        btn_frame.pack(fill="x", pady=10)

        buttons = [
            ("➕ Tambah User", self.add_user, "#4caf50"),
            ("✏️ Edit User", self.edit_user, "#2196f3"),
            ("🗑️ Hapus User", self.delete_user, "#f44336"),
            ("🔄 Refresh", self.load_users, "#00c6ff")
        ]

        for text, command, color in buttons:
            tk.Button(btn_frame, text=text, command=command,
                    bg=color, fg="white",
                    font=("Segoe UI", 10, "bold"),
                    cursor="hand2", padx=20, pady=5).pack(side="left", padx=5)

        tree_frame = tk.Frame(self.main_content)
        tree_frame.pack(fill="both", expand=True, pady=10)

        self.user_tree = ttk.Treeview(tree_frame,
                                    columns=("ID", "Username", "Nama Lengkap", "Role", "Email"),
                                    show="headings")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.user_tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.user_tree.xview)

        self.user_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.user_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        self.user_tree.heading("ID", text="ID")
        self.user_tree.heading("Username", text="Username")
        self.user_tree.heading("Nama Lengkap", text="Nama Lengkap")
        self.user_tree.heading("Role", text="Role")
        self.user_tree.heading("Email", text="Email")

        for col in self.user_tree["columns"]:
            self.user_tree.column(col, width=100, minwidth=80)
        
        self.main_content.update_idletasks()

        self.load_users()
    
    def load_users(self):
        """Load users from database"""
        try:
            conn = connect_db()
            if not conn:
                return
            
            cursor = conn.cursor()
            cursor.execute("SELECT id_user, username, nama_lengkap, role, email FROM user ORDER BY id_user DESC")
            rows = cursor.fetchall()
            
            for item in self.user_tree.get_children():
                self.user_tree.delete(item)
            
            for row in rows:
                self.user_tree.insert("", "end", values=row)
            
            conn.close()
            
        except Error as e:
            messagebox.showerror("Error", f"Gagal memuat user: {e}")
    
    def add_user(self):
        """Add new user dialog (responsive)"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Tambah User")
        dialog.geometry("500x630")
        dialog.configure(bg="#0f2027")
        dialog.transient(self.root)
        dialog.grab_set()
        
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.safe_close_dialog(dialog))
        
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
        y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f'+{x}+{y}')
        
        tk.Label(dialog, text="Tambah User Baru", bg="#0f2027", fg="white",
                font=("Segoe UI", 14, "bold")).pack(pady=20)
        
        frame = tk.Frame(dialog, bg="#0f2027")
        frame.pack(pady=10, padx=20)
        
        for i in range(6):
            frame.grid_rowconfigure(i, weight=1)
        frame.grid_columnconfigure(1, weight=1)
        
        tk.Label(frame, text="Username:", bg="#0f2027", fg="white").grid(row=0, column=0, pady=5, padx=10, sticky="w")
        username_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        username_entry.grid(row=0, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Password:", bg="#0f2027", fg="white").grid(row=1, column=0, pady=5, padx=10, sticky="w")
        password_entry = tk.Entry(frame, width=30, show="*", bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        password_entry.grid(row=1, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Nama Lengkap:", bg="#0f2027", fg="white").grid(row=2, column=0, pady=5, padx=10, sticky="w")
        nama_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        nama_entry.grid(row=2, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Email:", bg="#0f2027", fg="white").grid(row=3, column=0, pady=5, padx=10, sticky="w")
        email_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        email_entry.grid(row=3, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Role:", bg="#0f2027", fg="white").grid(row=4, column=0, pady=5, padx=10, sticky="w")
        role_combo = ttk.Combobox(frame, values=["admin", "kasir"], width=27)
        role_combo.grid(row=4, column=1, pady=5, sticky="ew")
        role_combo.set("kasir")
        
        def save_user():
            try:
                if not username_entry.get() or not password_entry.get():
                    messagebox.showwarning("Peringatan", "Username dan password harus diisi!")
                    return
                
                conn = connect_db()
                if not conn:
                    return
                
                cursor = conn.cursor()
                hashed = hash_password(password_entry.get())
                query = """
                INSERT INTO user (username, password, nama_lengkap, role, email)
                VALUES (%s, %s, %s, %s, %s)
                """
                cursor.execute(query, (
                    username_entry.get(),
                    hashed,
                    nama_entry.get(),
                    role_combo.get(),
                    email_entry.get()
                ))
                conn.commit()
                conn.close()
                
                messagebox.showinfo("Sukses", "User berhasil ditambahkan")
                AudioPlayer.play_success()
                self.safe_close_dialog(dialog)
                self.load_users()
                
            except Error as e:
                messagebox.showerror("Error", f"Gagal menambah user: {e}")
                AudioPlayer.play_failed()
        
        button_frame = tk.Frame(frame, bg="#0f2027")
        button_frame.grid(row=5, column=0, columnspan=2, pady=20)
        
        tk.Button(button_frame, text="Simpan", command=save_user,
                 bg="#4caf50", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
        
        tk.Button(button_frame, text="Batal", 
                 command=lambda: self.safe_close_dialog(dialog),
                 bg="#f44336", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
    
    def edit_user(self):
        """Edit selected user"""
        selected = self.user_tree.selection()
        if not selected:
            messagebox.showwarning("Peringatan", "Pilih user yang akan diedit")
            return
        
        try:
            values = self.user_tree.item(selected[0])['values']
        except tk.TclError:
            messagebox.showwarning("Peringatan", "Item tidak valid")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Edit User")
        dialog.geometry("500x630")
        dialog.configure(bg="#0f2027")
        dialog.transient(self.root)
        dialog.grab_set()
        
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.safe_close_dialog(dialog))
        
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
        y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
        dialog.geometry(f'+{x}+{y}')
        
        tk.Label(dialog, text="Edit User", bg="#0f2027", fg="white",
                font=("Segoe UI", 14, "bold")).pack(pady=20)
        
        frame = tk.Frame(dialog, bg="#0f2027")
        frame.pack(pady=10, padx=20)
        
        for i in range(6):
            frame.grid_rowconfigure(i, weight=1)
        frame.grid_columnconfigure(1, weight=1)
        
        tk.Label(frame, text="Username:", bg="#0f2027", fg="white").grid(row=0, column=0, pady=5, padx=10, sticky="w")
        username_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        username_entry.grid(row=0, column=1, pady=5, sticky="ew")
        username_entry.insert(0, values[1])
        username_entry.config(state="readonly")
        
        tk.Label(frame, text="Password (kosongkan jika tidak diubah):", bg="#0f2027", fg="white").grid(row=1, column=0, pady=5, padx=10, sticky="w")
        password_entry = tk.Entry(frame, width=30, show="*", bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        password_entry.grid(row=1, column=1, pady=5, sticky="ew")
        
        tk.Label(frame, text="Nama Lengkap:", bg="#0f2027", fg="white").grid(row=2, column=0, pady=5, padx=10, sticky="w")
        nama_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        nama_entry.grid(row=2, column=1, pady=5, sticky="ew")
        nama_entry.insert(0, values[2])
        
        tk.Label(frame, text="Email:", bg="#0f2027", fg="white").grid(row=3, column=0, pady=5, padx=10, sticky="w")
        email_entry = tk.Entry(frame, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
        email_entry.grid(row=3, column=1, pady=5, sticky="ew")
        email_entry.insert(0, values[4] if len(values) > 4 else "")
        
        tk.Label(frame, text="Role:", bg="#0f2027", fg="white").grid(row=4, column=0, pady=5, padx=10, sticky="w")
        role_combo = ttk.Combobox(frame, values=["admin", "kasir"], width=27)
        role_combo.grid(row=4, column=1, pady=5, sticky="ew")
        role_combo.set(values[3])
        
        def update_user():
            try:
                conn = connect_db()
                if not conn:
                    return
                
                cursor = conn.cursor()
                if password_entry.get():
                    hashed = hash_password(password_entry.get())
                    query = """
                    UPDATE user 
                    SET password=%s, nama_lengkap=%s, role=%s, email=%s 
                    WHERE username=%s
                    """
                    cursor.execute(query, (
                        hashed,
                        nama_entry.get(),
                        role_combo.get(),
                        email_entry.get(),
                        values[1]
                    ))
                else:
                    query = "UPDATE user SET nama_lengkap=%s, role=%s, email=%s WHERE username=%s"
                    cursor.execute(query, (nama_entry.get(), role_combo.get(), email_entry.get(), values[1]))
                
                conn.commit()
                conn.close()
                
                messagebox.showinfo("Sukses", "User berhasil diupdate")
                AudioPlayer.play_success()
                self.safe_close_dialog(dialog)
                self.load_users()
                
            except Error as e:
                messagebox.showerror("Error", f"Gagal update user: {e}")
                AudioPlayer.play_failed()
        
        button_frame = tk.Frame(frame, bg="#0f2027")
        button_frame.grid(row=5, column=0, columnspan=2, pady=20)
        
        tk.Button(button_frame, text="Update", command=update_user,
                 bg="#2196f3", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
        
        tk.Button(button_frame, text="Batal", 
                 command=lambda: self.safe_close_dialog(dialog),
                 bg="#f44336", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).pack(side="left", padx=10)
    
    def delete_user(self):
        """Delete selected user"""
        selected = self.user_tree.selection()
        if not selected:
            messagebox.showwarning("Peringatan", "Pilih user yang akan dihapus")
            return
        
        if messagebox.askyesno("Konfirmasi", "Yakin ingin menghapus user ini?"):
            try:
                values = self.user_tree.item(selected[0])['values']
                conn = connect_db()
                if not conn:
                    return
                
                cursor = conn.cursor()
                cursor.execute("DELETE FROM user WHERE id_user=%s", (values[0],))
                conn.commit()
                conn.close()
                
                messagebox.showinfo("Sukses", "User berhasil dihapus")
                AudioPlayer.play_success()
                self.load_users()
                
            except Error as e:
                messagebox.showerror("Error", f"Gagal hapus user: {e}")
                AudioPlayer.play_failed()
    
    
    def show_settings(self):
        """Display settings view"""
        self.clear_main_content()
        
        header = tk.Frame(self.main_content, bg="#0f2027")
        header.pack(fill="x", pady=(0, 20))
        
        header_font_size = max(14, min(22, self.root.winfo_width() // 60))
        tk.Label(header, text="⚙️ Pengaturan Sistem", 
                bg="#0f2027", fg="white",
                font=("Segoe UI", header_font_size, "bold")).pack()
        
        notebook = ttk.Notebook(self.main_content)
        notebook.pack(fill="both", expand=True, pady=10)
        
        general_frame = tk.Frame(notebook, bg="#0f2027")
        notebook.add(general_frame, text="Umum")
        
        tk.Label(general_frame, text="Pengaturan Umum", bg="#0f2027", fg="white",
                font=("Segoe UI", 14, "bold")).pack(pady=20)
        
        settings_frame = tk.Frame(general_frame, bg="#0f2027")
        settings_frame.pack(pady=20)
        
        tk.Checkbutton(settings_frame, text="Auto Refresh Data (30 detik)", 
                      variable=self.auto_refresh_var, bg="#0f2027", fg="white",
                      selectcolor="#0f2027").grid(row=0, column=0, pady=10, sticky="w")
        
        tk.Checkbutton(settings_frame, text="Animasi Chart", 
                      variable=self.chart_animation_var, bg="#0f2027", fg="white",
                      selectcolor="#0f2027").grid(row=1, column=0, pady=10, sticky="w")
        
        db_frame = tk.Frame(notebook, bg="#0f2027")
        notebook.add(db_frame, text="Database")
        
        tk.Label(db_frame, text="Pengaturan Database", bg="#0f2027", fg="white",
                font=("Segoe UI", 14, "bold")).pack(pady=20)
        
        db_settings = tk.Frame(db_frame, bg="#0f2027")
        db_settings.pack(pady=20)
        
        settings_data = [
            ("Host:", "localhost"),
            ("User:", "root"),
            ("Password:", ""),
            ("Database:", "db_kasir")
        ]
        
        self.db_entries = []
        for i, (label, value) in enumerate(settings_data):
            tk.Label(db_settings, text=label, bg="#0f2027", fg="white").grid(row=i, column=0, pady=5, padx=10, sticky="w")
            entry = tk.Entry(db_settings, width=30, bg="#2a3f47", fg="#e0e0e0", insertbackground="white")
            entry.grid(row=i, column=1, pady=5, padx=10)
            entry.insert(0, value)
            self.db_entries.append(entry)
        
        tk.Button(db_settings, text="Simpan Pengaturan Database", 
                 command=self.save_db_settings,
                 bg="#4caf50", fg="white", font=("Segoe UI", 10, "bold"),
                 cursor="hand2", padx=20, pady=5).grid(row=len(settings_data), column=0, columnspan=2, pady=20)
        
        about_frame = tk.Frame(notebook, bg="#0f2027")
        notebook.add(about_frame, text="Tentang")
        
        tk.Label(about_frame, text="POS System - Point of Sale", bg="#0f2027", fg="#00c6ff",
                font=("Segoe UI", 16, "bold")).pack(pady=30)
        
        tk.Label(about_frame, text="Version 2.0", bg="#0f2027", fg="white",
                font=("Segoe UI", 10)).pack()
        
        tk.Label(about_frame, text="© 2024 - All Rights Reserved", bg="#0f2027", fg="gray",
                font=("Segoe UI", 9)).pack(pady=20)
        
        self.main_content.update_idletasks()
    
    def save_db_settings(self):
        """Save database settings (simulated)"""
        messagebox.showinfo("Info", "Pengaturan database akan diterapkan setelah restart aplikasi")
    
    
    def logout(self):
        """Logout from application"""
        if messagebox.askyesno("Konfirmasi", "Yakin ingin logout?"):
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
    
    
    def refresh_all_data(self):
        try:
            if not self.root.winfo_exists():
                return

            produk, user, transaksi, pendapatan = get_dashboard_data()
            
            if hasattr(self, 'cards_frame') and self.cards_frame.winfo_exists():
                self.create_cards([produk, user, transaksi, pendapatan])

            if hasattr(self, 'canvas') and self.canvas.winfo_exists():
                if self.current_view == "weekly":
                    self.chart_values = get_weekly_data()
                else:
                    self.chart_values = get_monthly_data()
                
                self.draw_bar_chart()

        except Exception as e:
            print(f"Error refreshing data: {e}")
    
    def update_clock(self):
        """Update clock display"""
        current_time = datetime.now().strftime("%H:%M:%S")
        current_date = datetime.now().strftime("%d/%m/%Y")
        self.clock.config(text=f"{current_date} | {current_time}")
        self.root.after(1000, self.update_clock)
    
    def auto_refresh(self):
        if not self.root.winfo_exists():
            return

        if self.auto_refresh_var.get():
            self.refresh_all_data()

        self.root.after(30000, self.auto_refresh)
        


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()  # Hide window until Dashboard is ready
    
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
    
    try:
        app = Dashboard(root, user_id, username)
        
        root.update_idletasks()
        width = root.winfo_width()
        height = root.winfo_height()
        x = (root.winfo_screenwidth() // 2) - (width // 2)
        y = (root.winfo_screenheight() // 2) - (height // 2)
        root.geometry(f'{width}x{height}+{x}+{y}')
        
        root.mainloop()
    except ValueError as e:
        print(f"Error: {e}")
        root.destroy()
        sys.exit(1)