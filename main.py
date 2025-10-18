# main.py (진단용 런처)
import sys, traceback

try:
    from ui_main import WeldApp
    app = WeldApp()
    app.mainloop()

except Exception as e:
    # GUI 팝업 + 콘솔에 Traceback 출력 + 종료 대기
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        message = f"{e}\n\n{traceback.format_exc()}"
        messagebox.showerror("Startup Error", message)
    except Exception:
        pass

    print("\n=== Startup Error Traceback ===\n", file=sys.stderr)
    print(traceback.format_exc(), file=sys.stderr)

    input("\n[엔터] 키를 누르면 종료합니다...")
