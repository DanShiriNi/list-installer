import tkinter as tk
from tkinter import messagebox, ttk
import os
import sys
import json
import copy
import requests
import threading
import webbrowser
from PIL import Image, ImageTk
import platform


class DropdownCheckbox(ttk.Frame):
    """Создаёт выпадающий список категорий с флажками для фильтрации."""

    def __init__(self, master, categories, on_change=None, **kwargs):
        """Инициализирует список категорий и обработчик их изменения."""
        super().__init__(master, **kwargs)
        self.categories = list(categories)
        self.on_change = on_change

        self.vars = {c: tk.BooleanVar(value=True) for c in self.categories}
        self.visible_categories = {c: True for c in self.categories}

        # Кнопка, открывающая список
        self.button = tk.Button(self, text="Сортировка ▾", command=self.toggle, font=("Arial", 10))
        self.button.pack(fill="x")

        # Всплывающее окно (создаётся лениво)
        self.popup = None
        # Закрывать при клике вне — вешаем обработчик на root
        self.winfo_toplevel().bind("<Button-1>", self._on_global_click, add="+")

    # ---------- открытие/закрытие ----------
    def toggle(self):
        """Переключает видимость всплывающего списка категорий."""
        if self.popup is not None and self.popup.winfo_exists():
            self.close()
            self.button.config(text="Сортировка ▾")
        else:
            self.open()
            self.button.config(text="Сортировка ▴")

    def open(self):
        """Открывает всплывающий список категорий."""
        if self.popup is not None and self.popup.winfo_exists():
            return

        self.popup = tk.Toplevel(self)
        self.popup.wm_overrideredirect(True)   # без рамки и заголовка
        self.popup.attributes("-topmost", True)

        # Слегка «утопленная» рамка для вида
        border = tk.Frame(self.popup, bd=1, relief="solid")
        border.pack(fill="both", expand=True)

        for cat in self.categories:
            cb = tk.Checkbutton(
                border,
                text=cat,
                variable=self.vars[cat],
                anchor="w",
                command=self._on_check,
                font=("Arial", 10)
            )
            cb.pack(fill="x", padx=4, pady=1)

        # Позиционируем под кнопкой
        self.update_idletasks()
        x = self.button.winfo_rootx()
        y = self.button.winfo_rooty() + self.button.winfo_height()
        self.popup.geometry(f"+{x}+{y}")

    def close(self):
        """Закрывает всплывающий список категорий."""
        if self.popup is not None and self.popup.winfo_exists():
            self.popup.destroy()
        self.popup = None
        self.button.config(text="Сортировка ▾")

    def _on_check(self):
        """Обновляет видимые категории и уведомляет внешний обработчик."""
        for cat in self.categories:
            self.visible_categories[cat] = self.vars[cat].get()
        if self.on_change:
            self.on_change(self.visible_categories)
        else:
            print(self.visible_categories)

    def _on_global_click(self, event):
        """Закрывает список при клике вне него и вне кнопки."""
        if self.popup is None or not self.popup.winfo_exists():
            return
        # Координаты клика
        widget = event.widget
        # Если клик внутри popup — не закрываем
        w = widget
        while w is not None:
            if w == self.popup:
                return
            w = getattr(w, "master", None)
        # Если клик по самой кнопке — toggle сам разберётся
        if widget == self.button:
            return
        self.close()


class App(tk.Tk):
    """Предоставляет главное окно приложения для выбора программ."""

    def __init__(self):
        """Инициализирует окно, данные программ и элементы интерфейса."""
        super().__init__()
        self.setup_styles()
        self.center_window()
        self.title("Установка программ")
        self.iconbitmap(sys.argv[0])
        self.resizable(True, True)

        self.json_name = "src/json/programs.json"
        self.programs = {}
        self.categories = []
        self.start_programs = {}
        self.undownloaded_programs_list = []

        self.program_download_frame = None
        self.program_list_frame = None
        self.program_icon_label = None
        self.program_install_icon_label = None
        self.program_install_description_label = None
        self.program_description_label = None
        self.current_icon_image = None
        self.current_install_icon_image = None
        self.program_name_label = None
        self.program_install_title_label = None
        self.success_text = None
        self.program_list_progress = None
        self.download_button = None
        self.agree_only_undownloaded = None
        self.programs_var = None
        self.programs_listbox = None

        self.page_index = 0
        self.loading_label = None
        self.install_loading_label = None
        self.install_window_close_handler = None

        self.load_folders()
        self.load_json()
        self.preload_all_icons()
        self.load_structure()
        self.show_current_program()
        self.update_progress()
        self.go_to_download_page()
        
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

    def on_closing(self):
        """Завершает работу приложения, предлагая сохранить прогресс загрузки."""
        if self.programs != self.start_programs:
            result = messagebox.askyesnocancel(
                title="Подтверждение выхода",
                message="Сохранить ли прогресс загрузки? (JSON-файл будет перезаписан)",
                icon="question"
            )
            
            if result is None:
                return

            if result:
                try:
                    if os.path.exists(self.json_name):
                        backup_name = self.json_name + ".backup"
                        try:
                            import shutil
                            shutil.copy2(self.json_name, backup_name)
                        except:
                            pass
                    with open(self.json_name, "w", encoding='utf-8') as f:
                        json.dump(self.programs, f, ensure_ascii=False, indent=4)
                except Exception as e:
                    messagebox.showerror("Ошибка", f"Не удалось сохранить прогресс: {e}")
        self.destroy()

    def setup_styles(self):
        """Настраивает стили кнопок и элементов интерфейса."""
        style = ttk.Style(self)
        style.theme_use('clam')
        
        style.configure('TButton', font=('Arial', 12, 'bold'), padding=6, borderwidth=0, relief='flat')
        style.configure('Green.TButton', foreground='white', background='green', borderwidth=0, relief='flat', font=('Arial', 12, 'bold'))
        style.map('Green.TButton', background=[('active', 'dark green')])
        style.configure('Blue.TButton', foreground='white', background='#0078D7', borderwidth=0, relief='flat', font=('Arial', 12, 'bold'))
        style.map('Blue.TButton', background=[('active', '#005a9e')])
        style.configure('WhiteBlue.TButton', foreground='#0078D7', background='white', borderwidth=0, relief='flat', font=('Arial', 12, 'bold'))
        style.map('WhiteBlue.TButton', background=[('active', '#e6e6e6')])
        style.configure('TransparentBlue.TButton', foreground='#0078D7', background=self.cget('bg'), borderwidth=0, relief='flat', font=('Arial', 36, 'bold'))
        style.map('TransparentBlue.TButton', background=[('active', '#e6e6e6')], relief=[('pressed', 'sunken')])

    def center_window(self):
        """Размещает окно приложения по центру экрана."""
        self.update_idletasks()
        w = 600
        h = 600
        x = (self.winfo_screenwidth() // 2) - (w // 2)
        y = (self.winfo_screenheight() // 2) - (h // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def load_folders(self):
        """Создаёт каталоги для иконок и файла данных."""
        os.makedirs("src/icons/", exist_ok=True)
        os.makedirs("src/json/", exist_ok=True)

    def get_platform_string(self):
        """Получаем название ОС"""
        system = platform.system().lower()
        machine = platform.machine().lower()
        sys_platform = sys.platform.lower()

        # Проверка на Android (Важно проверить до Linux, так как Android работает на ядре Linux)
        if sys_platform == 'android' or os.environ.get('ANDROID_ROOT'):
            return "android"

        # Проверка на iOS
        if system == 'ios' or sys_platform == 'iphoneos':
            return "ios"

        is_x86_64 = machine in ('x86_64', 'amd64')
        is_arm64 = machine in ('arm64', 'aarch64')

        # Проверка на Windows
        if system == 'windows':
            if is_x86_64:
                return "windows_x86_64"
            elif is_arm64:
                return "windows_arm_64"

        # Проверка на Linux
        if system == 'linux':
            if is_x86_64:
                return "linux_x86_64"
            elif is_arm64:
                return "linux_arm_64"

        # Проверка на macOS (в Python macOS определяется как 'Darwin')
        if system == 'darwin':
            if is_x86_64:
                return "macos_x86_64"
            elif is_arm64:
                return "macos_arm_64"

        # Если система или архитектура не распознаны
        return None

    def load_json(self):
        """Загружает список программ из локального или удалённого JSON-файла."""
        try:
            if not os.path.exists(self.json_name):
                os_json_path = self.get_platform_string()
                if not os_json_path:
                    raise Exception("Для текущей операционной системы не был собран список программ.")

                url = f'https://raw.githubusercontent.com/DanShiriNi/list-installer/main/src/json/{os_json_path}_programs.json'
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
                    'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
                    'Referer': 'https://www.google.com/',
                }
                headers.update({
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Connection': 'keep-alive',
                    'Sec-Fetch-Dest': 'image',
                    'Sec-Fetch-Mode': 'no-cors',
                    'Sec-Fetch-Site': 'cross-site',
                })
                response = requests.get(url)
                response.raise_for_status()
                with open(self.json_name, "w", encoding='utf-8') as f:
                    f.write(response.text)
            with open(self.json_name, "r", encoding='utf-8') as f:
                self.start_programs = json.load(f)
                for program in self.start_programs.values():
                    program.setdefault("IsDownloaded", False)
                self.categories = list({category for item in self.start_programs.values() for category in item["Categories"]})
                self.programs = copy.deepcopy(self.start_programs)
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка при загрузке JSON-файла: {e}")
            sys.exit(1)
        self.undownloaded_programs_list = [
            name for name, data in self.programs.items()
            if not data.get("IsDownloaded", False)
        ]

    def get_icon_cache_path(self, program_name):
        """Возвращает путь к кэшированной иконке программы."""
        safe_name = program_name.lower().replace(' ', '_').replace(':', '')
        return f"src/icons/{safe_name}.png"

    def download_and_cache_icon(self, show_loading_label_func, program_name, callback):
        """Загружает и кэширует иконку программы в фоновом потоке."""
        def task():
            """Получает и сохраняет иконку, затем передаёт её интерфейсу."""
            icon_url = self.programs[program_name].get("Icon")
            if not icon_url:
                self.after(0, callback, None)
                return

            cache_path = self.get_icon_cache_path(program_name)
            if os.path.exists(cache_path):
                self.after(0, lambda: self._load_icon_from_file(cache_path, callback))
                return
            
            show_loading_label_func()

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
                'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
                'Referer': 'https://www.google.com/',
            }

            if "upload.wikimedia.org" in icon_url:
                headers.update({
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Connection': 'keep-alive',
                    'Sec-Fetch-Dest': 'image',
                    'Sec-Fetch-Mode': 'no-cors',
                    'Sec-Fetch-Site': 'cross-site',
                })
            try:
                response = requests.get(icon_url, stream=True, timeout=(5, 30), headers=headers)
                response.raise_for_status()
                img = Image.open(response.raw)
                img.save(cache_path, "PNG")
                self.after(0, lambda: self._load_icon_from_file(cache_path, callback))
            except requests.RequestException:
                self.after(0, callback, None)

        threading.Thread(target=task, daemon=True).start()

    def _load_icon_from_file(self, path, callback):
        """Читает иконку из файла, изменяет размер и вызывает callback."""
        try:
            img = Image.open(path).convert("RGBA")
            width, height = img.size
            target_size = (256, 256)

            # Если хотя бы одна сторона меньше 128 пикселей — используем NEAREST,
            # чтобы сохранить чёткость пиксельных/маленьких иконок.
            if width < 128 or height < 128:
                resample_filter = Image.Resampling.NEAREST if hasattr(Image, "Resampling") else Image.NEAREST
            # Иначе — LANCZOS для качественного сглаживания больших изображений.
            else:
                resample_filter = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS

            scale = min(target_size[0] / width, target_size[1] / height)
            resized_size = (max(1, round(width * scale)), max(1, round(height * scale)))
            img = img.resize(resized_size, resample_filter)
            canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))
            position = (
                (target_size[0] - resized_size[0]) // 2,
                (target_size[1] - resized_size[1]) // 2,
            )
            canvas.alpha_composite(img, dest=position)
            img = canvas
            photo = ImageTk.PhotoImage(img)
            callback(photo)
        except Exception as e:
            messagebox.showwarning("Ошибка", f"Ошибка чтения иконки {path}: {e}")
            callback(None)

    def update_program_icon(self, program_name):
        """Обновляет иконку программы на основной странице."""
        def set_icon(photo):
            """Показывает загруженную иконку текущей программы."""
            if self.program_name_label.cget("text") == program_name:
                if photo:
                    self.hide_loading_label()
                    self.program_icon_label.config(image=photo, text="")
                    self.current_icon_image = photo
                else:
                    self.program_icon_label.config(image="", text="❌")
                    self.current_icon_image = None

        self.download_and_cache_icon(self.show_loading_label, program_name, set_icon)
    
    def show_loading_label(self, icon_label=None, title_label=None, loading_label_attr="loading_label"):
        """Показывает индикатор загрузки вместо иконки программы."""
        if icon_label is None:
            icon_label = self.program_icon_label
            title_label = self.program_name_label
        elif not icon_label or not icon_label.winfo_exists():
            return

        loading_label = getattr(self, loading_label_attr)
        if loading_label and (
            not loading_label.winfo_exists()
            or loading_label.master is not icon_label.master
        ):
            loading_label = None
            setattr(self, loading_label_attr, None)
        if not loading_label:
            loading_label = tk.Label(
                icon_label.master,
                text="⏳ Загрузка...", 
                font=("Arial", 14)
            )
            setattr(self, loading_label_attr, loading_label)
        
        icon_label.pack_forget()
        loading_label.pack(pady=5, before=title_label)
    
    def hide_loading_label(self, icon_label=None, title_label=None, loading_label_attr="loading_label"):
        """Скрывает индикатор загрузки и возвращает иконку программы."""
        if icon_label is None:
            icon_label = self.program_icon_label
            title_label = self.program_name_label
        loading_label = getattr(self, loading_label_attr)
        if loading_label:
            loading_label.pack_forget()
        if icon_label and icon_label.winfo_exists():
            icon_label.pack(pady=5, before=title_label)

    def preload_all_icons(self):
        """Запускает предварительную загрузку отсутствующих иконок."""
        def task():
            """Сохраняет в кэш иконки программ, которых там ещё нет."""
            for prog_name, prog_data in self.programs.items():
                cache_path = self.get_icon_cache_path(prog_name)
                if os.path.exists(cache_path):
                    continue
                icon_url = prog_data.get("Icon")
                if not icon_url:
                    continue
                self._save_icon_from_url(icon_url, cache_path)
        threading.Thread(target=task, daemon=True).start()

    def _save_icon_from_url(self, url, cache_path):
        """Загружает и сохраняет иконку по URL."""
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
            'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8',
            'Referer': 'https://www.google.com/',
        }

        if "upload.wikimedia.org" in url:
            headers.update({
                'Accept-Encoding': 'gzip, deflate, br',
                'Connection': 'keep-alive',
                'Sec-Fetch-Dest': 'image',
                'Sec-Fetch-Mode': 'no-cors',
                'Sec-Fetch-Site': 'cross-site',
            })
        try:
            response = requests.get(url, stream=True, timeout=(5, 30), headers=headers)
            response.raise_for_status()
            img = Image.open(response.raw)
            img.save(cache_path, "PNG")
            return True
        except Exception as e:
            return False

    def show_current_program(self):
        """Показывает текущую программу."""
        if len(self.undownloaded_programs_list) == 0:
            self.program_name_label.config(text="Все программы установлены!")
            self.program_description_label.config(text="")
            self.download_button.config(state="disabled")
            self.hide_loading_label()
            self.program_icon_label.config(image="", text="✅")
            return
        if self.page_index >= len(self.undownloaded_programs_list):
            self.page_index = 0
        
        program_name = self.undownloaded_programs_list[self.page_index]
        self.program_name_label.config(text=program_name)
        self.program_categories_label.config(text="\n".join(self.programs[program_name]['Categories']))
        description = self.programs[program_name].get('Description', '')
        self.program_description_label.config(text=description)

        program_weight = self.programs[program_name]['Weight']
        if program_weight < 1:
            self.download_button.config(state="normal", text=f"Установить (~{self.programs[program_name]['Weight'] * 1024} MB)")
        else:
            self.download_button.config(state="normal", text=f"Установить (~{self.programs[program_name]['Weight']} GB)")
        
        self.update_program_icon(program_name)

    def update_progress(self):
        """Обновляет отображение количества установленных программ."""
        done = len(self.programs) - len(self.undownloaded_programs_list)
        total = len(self.programs)
        percent = (done / total * 100) if total else 0
        text = f"Готово: {done}/{total} ({percent:.1f}%)"
        if hasattr(self, 'success_text'):
            self.success_text.config(text=text)
        if hasattr(self, 'program_list_progress'):
            self.program_list_progress.config(text=text)

    def reload_download(self):
        """Сбрасывает отметки установки после подтверждения пользователя."""
        if not messagebox.askyesno(
            title="Подтверждение операции",
            message="Вы уверены, что хотите выполнить это действие?\nПрогресс установки начнётся с нуля."
        ):
            return
        for prog in self.programs.values():
            prog["IsDownloaded"] = False
        self.undownloaded_programs_list = list(self.programs.keys())
        self.page_index = 0
        self.show_current_program()
        self.update_progress()
        self.go_to_download_page()

    def go_to_prev(self):
        """Показывает предыдущую программу в списке."""
        if not self.undownloaded_programs_list:
            return
        self.page_index = (self.page_index - 1) % len(self.undownloaded_programs_list)
        self.show_current_program()

    def go_to_next(self):
        """Показывает следующую программу в списке."""
        if not self.undownloaded_programs_list:
            return
        self.page_index = (self.page_index + 1) % len(self.undownloaded_programs_list)
        self.show_current_program()

    def update_install_program_icon(self, program_name):
        """Обновляет иконку программы в окне установки."""
        install_icon_label = self.program_install_icon_label

        def set_icon(photo):
            """Показывает иконку, если окно установки ещё актуально."""
            if not install_icon_label or not install_icon_label.winfo_exists():
                return
            if self.program_install_icon_label is not install_icon_label:
                return
            try:
                if photo:
                    self.hide_loading_label(
                        install_icon_label,
                        self.program_install_title_label,
                        "install_loading_label",
                    )
                    install_icon_label.config(image=photo, text="")
                    self.current_install_icon_image = photo
                else:
                    install_icon_label.config(image="", text="❌")
                    self.current_install_icon_image = None
            except tk.TclError:
                return

        self.download_and_cache_icon(
            lambda: self.show_loading_label(
                self.program_install_icon_label,
                self.program_install_title_label,
                "install_loading_label",
            ),
            program_name,
            set_icon,
        )

    def show_install_window(self, program_name):
        """Показывает окно со способами установки выбранной программы."""
        previous_frame = None
        for frame in (self.program_download_frame, self.program_list_frame):
            if frame.winfo_ismapped():
                previous_frame = frame
                frame.pack_forget()
                break

        install_frame = tk.Frame(self)
        install_frame.pack(fill=tk.BOTH, expand=True)

        mousewheel_binding = None

        def close_install_frame():
            """Закрывает окно установки и возвращает предыдущую страницу."""
            if self.install_window_close_handler is close_install_frame:
                self.install_window_close_handler = None
            if mousewheel_binding is not None:
                self.unbind_all("<MouseWheel>")
            install_frame.destroy()
            if previous_frame and previous_frame.winfo_exists():
                previous_frame.pack(fill=tk.BOTH, expand=True)

        self.install_window_close_handler = close_install_frame

        close_button = tk.Button(
            install_frame,
            text="Закрыть",
            command=close_install_frame,
            takefocus=False
        )
        close_button.pack(fill=tk.X)

        canvas = tk.Canvas(install_frame, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(install_frame, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollable_frame = tk.Frame(canvas)
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

        def update_scroll_region(event=None):
            """Обновляет область прокрутки по размеру содержимого."""
            canvas.configure(scrollregion=canvas.bbox("all"))
            content_height = scrollable_frame.winfo_reqheight()
            if content_height <= canvas.winfo_height():
                canvas.yview_moveto(0)

        scrollable_frame.bind(
            "<Configure>",
            update_scroll_region
        )
        canvas.bind(
            "<Configure>",
            lambda e: (canvas.itemconfig(canvas_window, width=e.width), update_scroll_region())
        )

        def scroll_canvas(event):
            """Прокручивает содержимое окна колесом мыши."""
            if scrollable_frame.winfo_reqheight() > canvas.winfo_height():
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        mousewheel_binding = canvas.bind_all(
            "<MouseWheel>",
            lambda e: scroll_canvas(e) if canvas.winfo_exists() else None
        )

        self.program_install_title_label = tk.Label(
            scrollable_frame,
            text=f"Установка программы\n{program_name}",
            font=("Arial", 14, "bold"),
            wraplength=560,
            justify=tk.CENTER,
        )
        self.program_install_title_label.pack(pady=(10, 5))

        description = self.programs[program_name].get("Description", "")
        if description:
            self.program_install_description_label = tk.Label(
                scrollable_frame,
                text=f"{description}",
                font=("Arial", 10),
                justify=tk.CENTER,
                wraplength=584,
                anchor="w",
            )
            self.program_install_description_label.pack(pady=(0, 10))

        self.program_install_icon_label = tk.Label(scrollable_frame, text="", width=256, height=256)
        self.program_install_icon_label.pack(pady=5)

        self.show_loading_label(
            self.program_install_icon_label,
            self.program_install_title_label,
            "install_loading_label",
        )
        self.update_install_program_icon(program_name)

        installer_msg = "Чтобы установить программу, перейдите по ресурсам ниже:"
        tk.Label(scrollable_frame, text=installer_msg, font=("Arial", 10, "bold")).pack(pady=(20, 10))

        installation_methods = self.programs[program_name]["URLs"]

        methods_frame = tk.Frame(scrollable_frame)
        methods_frame.pack(pady=5, fill=tk.X)
        method_tabs_row = tk.Frame(methods_frame)
        method_tabs_row.pack(fill=tk.X)
        method_tabs_row.grid_columnconfigure(0, weight=1)
        method_tabs_row.grid_columnconfigure(2, weight=1)
        border_color = "#9e9a91"
        left_tab_rule = tk.Frame(
            method_tabs_row,
            bg=border_color,
            height=1,
            cursor="arrow",
            takefocus=False,
        )
        left_tab_rule.grid(row=0, column=0, sticky="sew")
        method_tabs = tk.Frame(method_tabs_row)
        method_tabs.grid(row=0, column=1)
        right_tab_rule = tk.Frame(
            method_tabs_row,
            bg=border_color,
            height=1,
            cursor="arrow",
            takefocus=False,
        )
        right_tab_rule.grid(row=0, column=2, sticky="sew")
        methods_content = tk.Frame(methods_frame)
        methods_content.pack(fill=tk.X)
        content_edges = (
            tk.Frame(methods_content, bg=border_color, width=1, cursor="arrow", takefocus=False),
            tk.Frame(methods_content, bg=border_color, width=1, cursor="arrow", takefocus=False),
        )
        content_edges[0].place(x=0, y=0, relheight=1)
        content_edges[1].place(relx=1, x=-1, y=0, relheight=1)
        content_bottom_border = tk.Frame(
            methods_frame,
            bg=border_color,
            height=1,
            cursor="arrow",
            takefocus=False,
        )
        content_bottom_border.pack(fill=tk.X)
        content_bottom_border.pack_propagate(False)
        method_buttons = []
        for method_name, urls in installation_methods.items():
            installer_frame = tk.Frame(methods_content)
            method_tab = tk.Frame(method_tabs, bg=self.cget("bg"), takefocus=False)
            method_tab.pack(side=tk.LEFT)
            method_label = tk.Label(
                method_tab,
                text=method_name,
                bg=self.cget("bg"),
                cursor="hand2",
                padx=8,
                pady=4,
            )
            method_label.pack()
            tab_edges = {
                "top": tk.Frame(method_tab, bg=border_color, height=1),
                "left": tk.Frame(method_tab, bg=border_color, width=1),
                "right": tk.Frame(method_tab, bg=border_color, width=1),
                "bottom": tk.Frame(method_tab, bg=border_color, height=1),
            }
            tab_edges["top"].place(x=0, y=0, relwidth=1)
            tab_edges["left"].place(x=0, y=0, relheight=1)
            tab_edges["right"].place(relx=1, x=-1, y=0, relheight=1)
            tab_edges["bottom"].place(x=0, rely=1, y=-1, relwidth=1)
            method_buttons.append((method_tab, method_label, installer_frame, tab_edges))

            for url in urls:
                url_text = url if len(url) <= 64 else url[:64] + "..."
                lbl = tk.Label(
                    installer_frame,
                    text=url_text,
                    fg="blue",
                    cursor="hand2",
                    font=("Arial", 9, "underline"),
                )
                lbl.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
                lbl.pack(anchor=tk.CENTER, pady=2)

        def select_method(selected_frame):
            """Показывает содержимое выбранного метода установки."""
            for _, _, frame, edges in method_buttons:
                frame.pack_forget()
                for edge_name, edge in edges.items():
                    if edge_name == "bottom" and frame is not selected_frame:
                        edge.place(x=0, rely=1, y=-1, relwidth=1)
                    elif edge_name != "bottom" and frame is selected_frame:
                        if edge_name == "top":
                            edge.place(x=0, y=0, relwidth=1)
                        elif edge_name == "left":
                            edge.place(x=0, y=0, relheight=1)
                        else:
                            edge.place(relx=1, x=-1, y=0, relheight=1)
                    else:
                        edge.place_forget()
            selected_frame.pack(fill=tk.X, padx=0, pady=0)

        for tab, label, frame, _ in method_buttons:
            tab.bind("<Button-1>", lambda event, target=frame: select_method(target))
            label.bind("<Button-1>", lambda event, target=frame: select_method(target))

        if method_buttons:
            select_method(method_buttons[0][2])

        mods_urls = self.programs[program_name]["ModsURLs"]

        if len(mods_urls) > 0:
            mods_msg = "Также можно установить модификации:"
            tk.Label(scrollable_frame, text=mods_msg, font=("Arial", 10, "bold")).pack(pady=(10, 10))

            mods_frame = tk.Frame(scrollable_frame)
            mods_frame.pack(pady=5)
            for url in mods_urls:
                url_text = url if len(url) <= 80 else url[:80] + "..."
                lbl = tk.Label(mods_frame, text=url_text, fg="blue", cursor="hand2",
                            font=("Arial", 9, "underline"))
                lbl.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))
                lbl.pack(pady=2)

    def download_program(self):
        """Открывает окно установки текущей программы."""
        if not self.undownloaded_programs_list:
            return
        program_name = self.undownloaded_programs_list[self.page_index]
        self.show_install_window(program_name)

    def access_program(self):
        """Отмечает текущую программу установленной и обновляет список."""
        if not self.undownloaded_programs_list:
            return
        prog_name = self.undownloaded_programs_list[self.page_index]
        self.programs[prog_name]["IsDownloaded"] = True
        self.undownloaded_programs_list.pop(self.page_index)
        if self.page_index >= len(self.undownloaded_programs_list) and self.undownloaded_programs_list:
            self.page_index = 0
        self.update_progress()
        self.show_current_program()

    def go_to_download_page(self):
        """Переключает интерфейс на страницу загрузки программ."""
        self.program_list_frame.pack_forget()
        self.program_download_frame.pack(fill="both", expand=True)

    def go_to_list_page(self):
        """Переключает интерфейс на полный список программ."""
        self.program_download_frame.pack_forget()
        self.update_program_list()
        self.program_list_frame.pack(fill="both", expand=True)

    def update_program_list(self):
        """Обновляет список с учётом выбранных категорий и статуса установки."""
        items = []
        for name, data in self.programs.items():
            if not any(self.visible_categories.get(category, False) for category in data["Categories"]):
                continue
            if self.agree_only_undownloaded.get() and data["IsDownloaded"]:
                continue
            marker = "❌" if not data["IsDownloaded"] else "✔"
            items.append(f"{marker} {name}")
        self.programs_var.set(items)

    def select_program(self, event):
        """Открывает окно установки выбранной в списке программы."""
        sel = self.programs_listbox.curselection()
        if sel:
            name = self.programs_listbox.get(sel[0])[2:]
            self.show_install_window(name)

    def filter_by_categories(self, visible_categories):
        """Фильтрует список программ по выбранным категориям."""
        self.visible_categories = visible_categories.copy()
        self.update_program_list()

    def load_structure(self):
        """Создаёт страницы, панели, кнопки и список программ."""
        self.program_download_frame = tk.Frame(self)

        reload_button = ttk.Button(self.program_download_frame, text="⟳", style="WhiteBlue.TButton", command=self.reload_download, takefocus=False)
        reload_button.grid(column=0, row=0, sticky="ewns")
        self.success_text = tk.Label(self.program_download_frame, text="Готово: ?/? (?%)", font=("Arial", 12), bg='white')
        self.success_text.grid(column=1, row=0, sticky="ewns")
        list_button = ttk.Button(self.program_download_frame, text="☰", style="WhiteBlue.TButton", command=self.go_to_list_page, takefocus=False)
        list_button.grid(column=2, row=0, sticky="ewns")

        prev_button = ttk.Button(self.program_download_frame, text="<", style="TransparentBlue.TButton", command=self.go_to_prev, takefocus=False)
        prev_button.grid(column=0, row=1, sticky="ewns")
        next_button = ttk.Button(self.program_download_frame, text=">", style="TransparentBlue.TButton", command=self.go_to_next, takefocus=False)
        next_button.grid(column=2, row=1, sticky="ewns")

        program_frame = tk.Frame(self.program_download_frame)
        program_frame.grid(column=1, row=1, sticky="nsew")

        self.program_categories_label = tk.Label(
            program_frame,
            text="",
            font=("Arial", 10),
            wraplength=400,
            justify=tk.CENTER,
        )
        self.program_categories_label.pack()

        self.program_icon_label = tk.Label(program_frame, text="", width=256, height=256)
        self.program_icon_label.pack(pady=5)

        self.program_name_label = tk.Label(
            program_frame,
            text="",
            font=("Arial", 14, "bold"),
            wraplength=400,
            justify=tk.CENTER,
        )
        self.program_name_label.pack()

        self.program_description_label = tk.Label(
            program_frame,
            text="",
            font=("Arial", 10),
            wraplength=420,
            justify=tk.CENTER,
        )
        self.program_description_label.pack(pady=(4, 0))

        install_frame = tk.Frame(self.program_download_frame)
        install_frame.grid(column=0, row=2, columnspan=3, sticky="ewns")

        self.download_button = ttk.Button(install_frame, text="Установить (?)", style="Blue.TButton", command=self.download_program, takefocus=False)
        self.download_button.grid(column=0, row=0, sticky="ewns")
        access_button = ttk.Button(install_frame, text="✔ Установлено", style="Green.TButton", command=self.access_program, takefocus=False)
        access_button.grid(column=1, row=0, sticky="ewns")

        self.program_download_frame.grid_columnconfigure(0, weight=1)
        self.program_download_frame.grid_columnconfigure(1, weight=0)
        self.program_download_frame.grid_columnconfigure(2, weight=1)

        self.program_download_frame.grid_rowconfigure(0, weight=1)
        self.program_download_frame.grid_rowconfigure(1, weight=3)
        self.program_download_frame.grid_rowconfigure(2, weight=1)

        install_frame.grid_columnconfigure(0, weight=1)
        install_frame.grid_columnconfigure(1, weight=1)
        install_frame.grid_rowconfigure(0, weight=1)

        self.program_list_frame = tk.Frame(self)

        top_list_frame = tk.Frame(self.program_list_frame)
        top_list_frame.pack(fill=tk.X)

        reload_list_button = ttk.Button(top_list_frame, text="⟳", style="WhiteBlue.TButton", command=self.reload_download, takefocus=False)
        reload_list_button.grid(column=0, row=0, sticky="ewns")
        self.program_list_progress = tk.Label(top_list_frame, text="Готово: ?/? (?%)", font=("Arial", 12), bg='white')
        self.program_list_progress.grid(column=1, row=0, sticky="ewns")
        download_page_button = ttk.Button(top_list_frame, text="⊡", style="WhiteBlue.TButton", command=self.go_to_download_page, takefocus=False)
        download_page_button.grid(column=2, row=0, sticky="ewns")

        top_list_frame.grid_columnconfigure(0, weight=1)
        top_list_frame.grid_columnconfigure(1, weight=0)
        top_list_frame.grid_columnconfigure(2, weight=1)
        top_list_frame.grid_rowconfigure(0, weight=1)

        top_categories_agree_frame = tk.Frame(self.program_list_frame)
        top_categories_agree_frame.pack(fill=tk.X)

        self.visible_categories = {category: True for category in self.categories}
        categories_checkbox = DropdownCheckbox(top_categories_agree_frame, self.categories, on_change=self.filter_by_categories)
        categories_checkbox.pack(side=tk.LEFT, fill=tk.Y)

        self.agree_only_undownloaded = tk.IntVar()
        checkbox = tk.Checkbutton(top_categories_agree_frame, text="Только не установленные", variable=self.agree_only_undownloaded, command=self.update_program_list, font=("Arial", 10))
        checkbox.pack(side=tk.RIGHT)

        self.programs_var = tk.StringVar(value=[])
        self.programs_listbox = tk.Listbox(self.program_list_frame, listvariable=self.programs_var, font=("Arial", 10))
        self.programs_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=1)

        programs_listbox_scrollbar = ttk.Scrollbar(self.program_list_frame, orient="vertical", command=self.programs_listbox.yview)
        programs_listbox_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.programs_listbox["yscrollcommand"] = programs_listbox_scrollbar.set
        self.programs_listbox.bind('<<ListboxSelect>>', self.select_program)

if __name__ == "__main__":
    app = App()
    app.mainloop()