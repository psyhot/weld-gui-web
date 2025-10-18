import tkinter as tk
from tkinter import ttk, messagebox, Toplevel
import numpy as np
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt

# [PATCH-1] 유니코드 안전 폰트/수식 설정 (Σ, ², ⁴, · 등)
matplotlib.rcParams["font.family"] = ["DejaVu Sans", "Malgun Gothic", "Segoe UI"]
matplotlib.rcParams["mathtext.fontset"] = "dejavusans"
matplotlib.rcParams["axes.unicode_minus"] = False

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from weld_solver import weld_stress


class WeldApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AISC 360 Fillet Weld Evaluator – Manual Run + Templates")
        self.minsize(1240, 720)

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except:
            pass
        style.configure(".", font=("Segoe UI", 10))

        # ===== 상단: 파라미터 & 버튼 =====
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(side="top", fill="x")

        self.a_entry = self._labeled_entry(top, "a (in):", "0.25", 0, 0)
        self.fexx_entry = self._labeled_entry(top, "FEXX (ksi):", "70", 0, 2)

        # [PATCH-2] ASCII만 사용 (in·lb → in*lb) : 폰트 충돌 최소화
        labels = ["Fx (lb)", "Fy (lb)", "Fz (lb)", "Mx (in·lb)", "My (in·lb)", "Mz (in·lb)"]
        defaults = ["3000", "2000", "4000", "12000", "-8000", "15000"]
        self.load_entries = []
        c0 = 4
        for k, (lb, df) in enumerate(zip(labels, defaults)):
            self.load_entries.append(self._labeled_entry(top, lb, df, 0, c0 + 2 * k))

        ttk.Button(top, text="Templates", command=self.open_templates).grid(row=0, column=c0 + 2 * len(labels), padx=8)
        ttk.Button(top, text="Run", command=self.run_calc).grid(row=0, column=c0 + 2 * len(labels) + 1, padx=6)

        # ===== 본문: 좌측(노드/요소) + 우측(플롯) =====
        body = ttk.Frame(self, padding=(8, 8))
        body.pack(side="top", fill="both", expand=True)

        left = ttk.Frame(body)
        left.pack(side="left", fill="y")

        # 좌측 섹션 제목
        ttk.Label(left, text="Node & Element Information", font=("Segoe UI", 10, "bold")).pack(
            side="top", anchor="w", pady=(0, 4))

        # ---------- Nodes (위) ----------
        frm_nodes = ttk.LabelFrame(left, text="Nodes")
        frm_nodes.pack(side="top", fill="x", padx=(0, 10), pady=(0, 8))

        # [NEW] 컬럼 헤더: Node ID / X (in) / Y (in)
        self._add_header_row(
            parent=frm_nodes,
            headers=[("Node ID", 8), ("X (in)", 12), ("Y (in)", 12)]
        )

        self.nodes_rows = []  # [(id_e, x_e, y_e), ...]
        self.nodes_container = ttk.Frame(frm_nodes)
        self.nodes_container.pack(fill="x")

        self._add_node_row(bind_enter=True)  # 기본 1줄 (ID 자동)
        ttk.Button(frm_nodes, text="+ Add Node", command=lambda: self._add_node_row(bind_enter=True)).pack(anchor="w", pady=4)

        # Elements (아래)
        frm_elems = ttk.LabelFrame(left, text="Elements (1-based index)")
        frm_elems.pack(side="top", fill="x", padx=(0, 10))

        # [NEW] 컬럼 헤더: Element ID / i node / j node
        self._add_header_row(
            parent=frm_elems,
            headers=[("Element ID", 12), ("i node", 10), ("j node", 10)]
        )

        self.elems_rows = []  # [(id_e, i_e, j_e), ...]
        self.elems_container = ttk.Frame(frm_elems)
        self.elems_container.pack(fill="x")

        self._add_elem_row(default=("E1", "", ""), bind_enter=True)  # 기본 1줄
        ttk.Button(frm_elems, text="+ Add Element", command=lambda: self._add_elem_row(bind_enter=True)).pack(anchor="w", pady=4)


        # 오른쪽 Plot (Canvas 만든직후에 서브플롯 여백 고정 + cax 생성해서 사이즈 유지)
        # 오른쪽 Plot
        right = ttk.Frame(body)
        right.pack(side="right", fill="both", expand=True)
        self.fig, self.ax = plt.subplots(figsize=(7.4,6.2), dpi=100)

        # [PATCH-A1] 메인 축 영역을 고정하기 위해 오른쪽 여백을 미리 예약
       # 본 플롯 여백을 넉넉히, 컬러바와 0.02 간격 확보
        self.fig.subplots_adjust(left=0.25, right=0.86, top=0.92, bottom=0.12)
        # # 컬러바 축을 오른쪽으로 살짝 더 띄우고, 세로도 균형 있게
        self.cax = self.fig.add_axes([0.88, 0.20, 0.028, 0.62])
        
        
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.cbar = None

        # [NEW] 자동 플롯 옵션 & 디바운스 타이머 핸들
        self.auto_plot = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text="Auto plot on edit", variable=self.auto_plot).pack(
            anchor="w", pady=(0, 6)
        )
        self._autoplot_job = None
        
        
        
        # === [VIZ-CFG] 플롯 미세조정 파라미터 ===
        self.viz = dict(
            node_size=170,          # 노드 점 크기
            node_label_font=9,      # 노드 번호 폰트                
            node_label_offset=0.05, # 노드 번호 오프셋(뷰 스팬 비율)

            elem_label_font=9,      # 요소 ID 폰트
            elem_label_offset=0.05,# 요소 라벨을 부재에 수직 방향으로 띄우는 정도(뷰 스팬 비율)

            arrow_len_pct=0.18,     # Fx/Fy 화살표 길이(뷰 스팬 비율)
            arrow_width=0.007,      # 화살표 두께
            pad_frac=0.28           # 자동 확대 여백(기존 0.2 → 0.28)
        )


        # 하단 Summary 창(Detail 완전 통합, 매 Run마다 갱신)
        self.result_box = tk.Text(self, height=9)
        # [PATCH-3] Text 위젯도 유니코드 되는 폰트로 고정 (Courier 회피)
        self.result_box.configure(font=("Segoe UI", 10))
        self.result_box.pack(side="bottom", fill="x", padx=10, pady=6)

        # 최초 빈 플롯(축만)
        self._draw_axes_only()
        self.canvas.draw()
    # [NEW] 입력 변경시 120ms 디바운스로 플롯 예약
    def _schedule_autoplot(self):
        if not getattr(self, "auto_plot", None) or not self.auto_plot.get():
            return
        if self._autoplot_job:
            self.after_cancel(self._autoplot_job)
        self._autoplot_job = self.after(120, self._plot_from_inputs_safely)

    # [NEW] 현재 입력만으로 footprint 스케치(응력 계산 없음)
    def _plot_from_inputs_safely(self):
        self._autoplot_job = None
        try:
            nodes = []
            for (id_e, x_e, y_e) in getattr(self, "nodes_rows", []):
                xs, ys = x_e.get().strip(), y_e.get().strip()
                if xs != "" and ys != "":
                    nodes.append([float(xs), float(ys)])  # 좌표만 사용

            elems = []
            for (id_e, i_e, j_e) in getattr(self, "elems_rows", []):
                is_, js = i_e.get().strip(), j_e.get().strip()
                if is_ != "" and js != "":
                    elems.append((int(is_) - 1, int(js) - 1))  # 1-based -> 0-based

            # 그리기
            self.ax.clear()
            if nodes:
                arr = np.array(nodes, float)
                xs, ys = arr[:, 0], arr[:, 1]
                self.ax.scatter(xs, ys, s=60, edgecolors="k", zorder=3)

            # [NEW] 각 노드에 라벨 표시 (살짝 위쪽으로)
                for idx, (x, y) in enumerate(nodes, start=1):
                    self.ax.text(x, y + 0.3, f"N{idx}", ha="center", va="bottom",
                                fontsize=9, color="blue", weight="bold")

            for (i, j) in elems:
                if 0 <= i < len(nodes) and 0 <= j < len(nodes):
                    self.ax.plot([nodes[i][0], nodes[j][0]], [nodes[i][1], nodes[j][1]], "k-", lw=2)



            # 보기 축/스케일
            if nodes:
                self._autoscale_from_nodes(nodes)
            else:
                self._draw_axes_only()
                return  # 축만 그리고 종료

            self._draw_xy_axes()
            self.ax.set_title("Footprint (live)")
            self.ax.grid(True, ls=":")
            self.canvas.draw()

        except Exception:
            # 타이핑 중 숫자 미완성(예: '-')일 수 있으므로 조용히 무시
            pass



    # ---------- 작은 유틸 ----------
    def _labeled_entry(self, parent, label, default, r, c):
        ttk.Label(parent, text=label).grid(row=r, column=c, sticky="e")
        e = ttk.Entry(parent, width=10)
        e.insert(0, default)
        e.grid(row=r, column=c + 1, sticky="w", padx=(4, 12))
        return e

    # [NEW] 컬럼 헤더 공용 유틸
    def _add_header_row(self, parent, headers):
        """
        headers: list of tuples (text, width)
        pack 기반 입력행과 가로폭을 맞추기 위해 동일한 pack(side='left') 사용
        """
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(4, 2))
        for text, w in headers:
            ttk.Label(row, text=text, width=w, anchor="center").pack(side="left", padx=2)


    def _add_node_row(self, default=None, bind_enter=False):
        row = ttk.Frame(self.nodes_container)
        row.pack(fill="x", pady=2)
        id_e = ttk.Entry(row, width=8)
        x_e = ttk.Entry(row, width=12)
        y_e = ttk.Entry(row, width=12)
        id_e.pack(side="left", padx=2)
        x_e.pack(side="left", padx=2)
        y_e.pack(side="left", padx=2)

        if default:
            # 템플릿 등에서 넘긴 값 우선
            id_e.insert(0, str(default[0]))
            x_e.insert(0, str(default[1]))
            y_e.insert(0, str(default[2]))
        else:
            # [NEW] 자동 ID: 현재 행 수 + 1
            next_id = len(self.nodes_rows) + 1
            id_e.insert(0, str(next_id))

        if bind_enter:
            for w in (id_e, x_e, y_e):
                w.bind("<Return>", lambda e: self._maybe_add_next_row(kind="node"))

        # (선택) 라이브 플롯을 쓰고 있다면 KeyRelease 바인딩 유지
        for w in (id_e, x_e, y_e):
            w.bind("<KeyRelease>", lambda e: self._schedule_autoplot())
            w.bind("<FocusOut>",  lambda e: self._schedule_autoplot())

        self.nodes_rows.append((id_e, x_e, y_e))

    def _add_elem_row(self, default=None, bind_enter=False):
        row = ttk.Frame(self.elems_container)
        row.pack(fill="x", pady=2)
        id_e = ttk.Entry(row, width=12)
        i_e  = ttk.Entry(row, width=10)
        j_e  = ttk.Entry(row, width=10)
        id_e.pack(side="left", padx=2)
        i_e.pack(side="left", padx=2)
        j_e.pack(side="left", padx=2)

        if default:
            # 템플릿 등에서 넘긴 값 우선
            id_e.insert(0, str(default[0]))
            i_e.insert(0, str(default[1]))
            j_e.insert(0, str(default[2]))
        else:
            # [NEW] 자동 Element ID: 현재 행 수 + 1
            next_eid = f"E{len(self.elems_rows) + 1}"
            id_e.insert(0, next_eid)

        if bind_enter:
            for w in (id_e, i_e, j_e):
                w.bind("<Return>", lambda e: self._maybe_add_next_row(kind="elem"))

        # (선택) 라이브 플롯 바인딩 유지
        for w in (id_e, i_e, j_e):
            w.bind("<KeyRelease>", lambda e: self._schedule_autoplot())
            w.bind("<FocusOut>",  lambda e: self._schedule_autoplot())

        self.elems_rows.append((id_e, i_e, j_e))


    def _maybe_add_next_row(self, kind):
        # 마지막 줄에서 Enter를 치면 다음 빈 줄 자동 생성
        if kind == "node":
            last = self.nodes_rows[-1]
            if any(w.get().strip() for w in last):
                self._add_node_row(bind_enter=True)
        else:
            last = self.elems_rows[-1]
            if any(w.get().strip() for w in last):
                self._add_elem_row(bind_enter=True)
        self._schedule_autoplot()

    # ---------- 템플릿 팝업 ----------
    def open_templates(self):
        win = Toplevel(self)
        win.title("Choose a Weld Footprint Template")
        win.geometry("380x320")
        ttk.Label(win, text="템플릿 선택 → 자동으로 Nodes/Elements 작성").pack(pady=8)

        # 템플릿 정의 (XY in, 원점 중심)
        templates = {
            "I (세로 1줄)": dict(nodes=[[0, -4], [0, 4]], elems=[("E1", 1, 2)]),
            "II (세로 2줄)": dict(
                nodes=[[-1.5, -4], [-1.5, 4], [1.5, -4], [1.5, 4]],
                elems=[("E1", 1, 2), ("E2", 3, 4)],
            ),
            "ㄷ (C-shape, 8x6)": dict(
                nodes=[[-4, -3], [-4, 3], [4, 3], [4, -3]],
                elems=[("E1", 1, 2), ("E2", 2, 3), ("E3", 3, 4)],
            ),
            "L (6x6)": dict(
                nodes=[[-3, -3], [-3, 3], [3, -3]],
                elems=[("E1", 1, 2), ("E2", 1, 3)],
            ),
            "ㅁ (사각 8x6)": dict(
                nodes=[[-4, -3], [4, -3], [4, 3], [-4, 3]],
                elems=[("E1", 1, 2), ("E2", 2, 3), ("E3", 3, 4), ("E4", 4, 1)],
            ),
            "대문자 I (상하 플랜지+웹)": dict(
                nodes=[[-4, 3], [4, 3], [0, 3], [0, -3], [-4, -3], [4, -3]],
                elems=[("E1", 1, 2), ("E2", 3, 4), ("E3", 5, 6)],  # 위 플랜지, 웹, 아래 플랜지
            ),
        }

        def apply_template(name):
            data = templates[name]
            # 기존 입력 지우고 새로 채우기
            for r in self.nodes_rows:
                for w in r:
                    w.master.destroy()
            for r in self.elems_rows:
                for w in r:
                    w.master.destroy()
            self.nodes_rows.clear()
            self.elems_rows.clear()

            # Nodes
            for k, (x, y) in enumerate(data["nodes"], start=1):
                self._add_node_row(default=(k, x, y), bind_enter=True)
            # Elements
            for (eid, i, j) in data["elems"]:
                self._add_elem_row(default=(eid, i, j), bind_enter=True)

            self._draw_axes_only()
            self._schedule_autoplot()
            win.destroy()

        # 버튼 나열
        for name in templates.keys():
            ttk.Button(win, text=name, command=lambda n=name: apply_template(n)).pack(fill="x", padx=16, pady=4)

    # ---------- 계산 & 플로팅 (Detail → Summary 완전 통합) ----------
    def run_calc(self):
        try:
            # 입력 파싱
            nodes = []
            for (id_e, x_e, y_e) in self.nodes_rows:
                if x_e.get().strip() and y_e.get().strip():
                    nodes.append([float(x_e.get()), float(y_e.get())])

            # --- 요소 파싱: ID도 함께 보존 ---
            # ID와 (i,j) 둘 다 준비: 시각화용 + 해석용
            elems_with_ids = []   # [(eid, i_idx, j_idx), ...]  → 플롯 라벨 표시에 사용
            elems_plain     = []  # [(i_idx, j_idx), ...]       → weld_stress 계산에 사용
            for (id_e, i_e, j_e) in self.elems_rows:
                if i_e.get().strip() and j_e.get().strip():
                    i = int(i_e.get()) - 1
                    j = int(j_e.get()) - 1
                    eid = (id_e.get().strip() or "")
                    elems_with_ids.append((eid, i, j))
                    elems_plain.append((i, j))

            if not nodes or not elems_plain:
                raise ValueError("노드/요소를 입력(또는 템플릿 선택)하세요.")



            a = float(self.a_entry.get())
            FEXX = float(self.fexx_entry.get()) * 1000.0
            loads = [float(e.get()) for e in self.load_entries]

            # 계산
            out = weld_stress(nodes, elems_plain, loads, a, FEXX)


            # ----- Summary 창 갱신 (Detail 통합) -----
            self.result_box.delete("1.0", "end")

            # [PATCH-4] ASCII 우선 표기 (in^2, in^4)
            summary_lines = []
            summary_lines.append(
                f"t={out['t']:.4f} in, L={out['L_total']:.3f} in, A={out['A']:.3f} in²"
            )
            summary_lines.append(
                f"Ix={out['Ix']:.3f}, Iy={out['Iy']:.3f}, J={out['J']:.3f} in⁴"
            )

            summary_lines.append(
                f"Max f_w={out['fmax']/1000:.3f} ksi | "
                f"LRFD={out['allow_LRFD']/1000:.1f} ksi, ASD={out['allow_ASD']/1000:.1f} ksi | "
                f"Status={'OK' if out['fmax'] <= out['allow_ASD'] else 'NG'}"
            )

            # ---- 여기서부터가 원래 Detail 내용(노드별 결과 등)을 Summary로 합친 부분 ----
            # out["node_results"] 마지막 컬럼이 f_w(psi)라고 가정 (기존 코드와 동일)
            node_fw = out["node_results"][:, -1]
            summary_lines.append("")
            summary_lines.append("--- Detail: Node Results (f_w in psi) ---")
            for idx, (xy, fw) in enumerate(zip(nodes, node_fw), start=1):
                x, y = xy
                summary_lines.append(f"Node {idx:>2}: x={x:>7.3f} in, y={y:>7.3f} in    | f_w={fw/1000:>5.2f} ksi")

            self.result_box.insert("end", "\n".join(summary_lines))

            # 플롯 업데이트
            self._draw_result(nodes, elems_with_ids, out, loads)




        except Exception as e:
            # 남아 있을 수 있는 예외를 메시지로만 띄우고 앱은 계속
            messagebox.showerror("Error", str(e))

    # ---- 축만 그리기(원점 기준 +X/+Y 표시) ----
    def _draw_axes_only(self):
        self.ax.clear()
        # 기본 보기 범위
        self.ax.set_xlim(-10, 10)
        self.ax.set_ylim(-8, 8)
        self._draw_xy_axes()
        self.ax.set_title("Footprint (origin at 0,0)")
        self.ax.grid(True, ls=":")
        self.canvas.draw()

    def _draw_xy_axes(self):
        self.ax.axhline(0, color="0.7", lw=1)
        self.ax.axvline(0, color="0.7", lw=1)
        
        # +X, +Y 방향 화살표 라벨
        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()

        # +X 라벨: x축 오른쪽 끝에서 왼쪽·위로 살짝 띄움 (offset)
        self.ax.annotate("+X",
            xy=(xlim[1], 0), xycoords="data",
            xytext=(-10, 5), textcoords="offset points",   # ←→ 좌우, ↑↓ 픽셀 단위 오프셋
            ha="right", va="bottom",
            fontsize=9, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="0.6", alpha=0.8)
        )

        # +Y 라벨: y축 위쪽 끝에서 오른쪽·아래로 살짝 띄움
        self.ax.annotate("+Y",
            xy=(0, ylim[1]), xycoords="data",
            xytext=(6, -8), textcoords="offset points",
            ha="left", va="top",
            fontsize=9, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="0.6", alpha=0.8)
        )

    def _draw_result(self, nodes, elems_with_ids, out, loads):
   
        # --- [1️⃣ 컬러바 안전 초기화 루틴] ---
        # self.cbar: 이전 컬러바 객체, self.cax: 컬러바용 축
        if getattr(self, "cbar", None):
            try:
                # 컬러바 객체 제거
                self.cbar.remove()
            except Exception:
                pass
        
        # 컬러바 축도 fig에서 완전히 제거 (없을 수도 있음)
        if hasattr(self.cbar, "ax") and self.cbar.ax in self.fig.axes:
            try:
                self.fig.delaxes(self.cbar.ax)
            except Exception:
                pass
        self.cbar = None     
        
        # --- [2️⃣ 컬러바 축(cax) 존재 확인 및 재생성] ---
        if not getattr(self, "cax", None) or self.cax not in self.fig.axes:
            self.cax = self.fig.add_axes([0.88, 0.20, 0.028, 0.62])
        else:
            # 존재할 경우 내용만 비우기
            try:
                self.cax.cla()
            except Exception:
                self.cax = self.fig.add_axes([0.88, 0.20, 0.028, 0.62])        
                     
        # [PATCH-A3] 컬러바 전용 축(cax)만 깨끗이 비우고 재사용 (메인 축 크기 고정)
        if hasattr(self, "cax") and self.cax:
            self.cax.cla()
        
        self.ax.clear()
            
        # 노드 좌표 배열화
        arr = np.array(nodes, float)
        xs, ys = arr[:, 0], arr[:, 1]
        fw = out["node_results"][:, -1]  # 노드별 f_w(psi)

        # --- 노드 점 산포도 + 컬러맵 ---
        sc = self.ax.scatter(xs, ys, c=fw, cmap="plasma",
                     s=self.viz["node_size"], edgecolors="k", zorder=3)
        
        # --- 요소 선 + 요소 ID 라벨 ---
        for (eid, i, j) in elems_with_ids:
            xi, yi = nodes[i][0], nodes[i][1]
            xj, yj = nodes[j][0], nodes[j][1]
            self.ax.plot([xi, xj], [yi, yj], "k-", lw=2, zorder=2)
                    # [PATCH-B1] 노드 라벨: 선과 겹치지 않도록 대각선 방향으로 소폭 오프셋
            xlim = self.ax.get_xlim(); ylim = self.ax.get_ylim()
            span = max(xlim[1] - xlim[0], ylim[1] - ylim[0])
            off = 0.05 * span  # 필요시 0.06~0.08로 키우면 더 띄워짐

            for idx, (x, y) in enumerate(nodes, start=1):
                self.ax.text(x + off*0.5, y + off*0.5, f"{idx}",
                            ha="left", va="bottom",
                            fontsize=9, color="k",
                            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="0.6", alpha=0.85),
                            zorder=6)



            
            mx, my = (xi + xj) / 2.0, (yi + yj) / 2.0
            # 법선 벡터(요소에 수직)로 살짝 밀기
            xlim = self.ax.get_xlim(); ylim = self.ax.get_ylim()
            span = max(xlim[1]-xlim[0], ylim[1]-ylim[0])
            off = self.viz["elem_label_offset"] * span
            vx, vy = (xj - xi, yj - yi)
            # 수직(법선): ( -vy, vx ), 정규화
            nv = (-(vy), vx)
            norm = (nv[0]**2 + nv[1]**2) ** 0.5 or 1.0
            nx, ny = (nv[0]/norm, nv[1]/norm)
            lx, ly = (mx + nx*off, my + ny*off)

            if eid:
                self.ax.text(lx, ly, str(eid), ha="center", va="center",
                            fontsize=self.viz["elem_label_font"], color="white",
                            bbox=dict(boxstyle="round,pad=0.2", fc=".3", ec="none", alpha=0.9),
                            zorder=5)
    
                

        # --- 노드 번호 라벨 ---
        # for idx, (x, y) in enumerate(nodes, start=1):
        #     self.ax.text(x, y, f"{idx}", ha="left", va="bottom",
        #                 fontsize=9, color="k",
        #                 bbox=dict(boxstyle="circle, pad=0.2", fc="lightblue", ec="none", alpha=0.7),
        #                 zorder=6)

        # 보기 범위 설정 후 축/제목
        self._autoscale_from_nodes(nodes)
        # 기존 컬러바 있으면 제거 (중복방지)
        if getattr(self, "cbar", None):
            try:
                self.cbar.remove()
            except Exception:
                pass
            self.cbar = None

        # 기존 컬러바 축(cax)이 있으면 내용만 비움 (같은 축 재사용)
        if getattr(self, "cax", None):
           self.cax.cla()

        # 새 컬러바를 cax에만 그림 (ax=self.ax 금지)
        self.cbar = self.fig.colorbar(sc, cax=self.cax, label="f_w (psi)", pad=0.02)


        # colorbar 이후 보조요소(축/타이틀) 추가
        self._draw_xy_axes()
        self.ax.set_title("Footprint & Node Stress (f_w)")
        self.ax.grid(True, ls=":")

        # 레이아웃/렌더
        # self.fig.tight_layout()
        self.canvas.draw_idle()
        self.canvas.flush_events()
        
        
            # --- 하중 작용점: weld footprint 도심(CG) 표시 ---
        def _centroid_of_footprint(nodes_, elems_w_ids_):
            totL = 0.0; cx = 0.0; cy = 0.0
            for (_, i, j) in elems_w_ids_:
                xi, yi = nodes_[i][0], nodes_[i][1]
                xj, yj = nodes_[j][0], nodes_[j][1]
                L = ((xj - xi)**2 + (yj - yi)**2) ** 0.5
                if L <= 0: 
                    continue
                mx, my = (xi + xj) * 0.5, (yi + yj) * 0.5
                cx += mx * L; cy += my * L; totL += L
            if totL > 0:
                return (cx / totL, cy / totL)
            # 요소 길이가 0이거나 비정상일 때: 노드 평균으로 폴백
            if nodes_:
                xs = [p[0] for p in nodes_]; ys = [p[1] for p in nodes_]
                return (sum(xs)/len(xs), sum(ys)/len(ys))
            return (0.0, 0.0)

        cgx, cgy = _centroid_of_footprint(nodes, elems_with_ids)
        self.ax.scatter([cgx], [cgy], s=64, c="k", marker="x", zorder=7, colorizer="red")

            # --- 범례: 하중 도심점 ---
        from matplotlib.lines import Line2D
        legend_handles = [
            Line2D([0], [0], marker='x', linestyle='None', color='k', markersize=8,
                label='Load point')
        ]
        
        # 최대응력하이라이트
        
        max_fw_idx = np.argmax(fw)
        xmax, ymax = xs[max_fw_idx], ys[max_fw_idx]
        self.ax.scatter([xmax], [ymax], s=400, facecolors='none', 
                        edgecolors='red', linewidths=3, zorder=10, label=f"Max f_w Node {max_fw_idx+1}")
        
        # 범례 업데이트
        max_handle = Line2D([0], [0], marker='o', linestyle='None', color='r', markersize=10, markeredgewidth=2, markerfacecolor='none', label='Max f_w Node')
        legend_handles.append(max_handle)
        self.ax.legend(handles=legend_handles, loc='upper left')
      
        
        # tight_layout 은 colorbar 다음에 호출
        # self.fig.tight_layout()

        # 나머지 보조요소 동일
        self.ax.grid(True, ls=":")
        self.canvas.draw_idle()
        self.canvas.flush_events()





    def _autoscale_from_nodes(self, nodes):
        xs = [p[0] for p in nodes]
        ys = [p[1] for p in nodes]
        if not xs or not ys:
            self.ax.set_xlim(-10, 10)
            self.ax.set_ylim(-8, 8)
            return
        xmin, xmax = min(xs), max(xs)
        ymin, ymax = min(ys), max(ys)
        pad = self.viz.get("pad_frac", 0.28)
        dx = max(2.0, (xmax - xmin) * pad)
        dy = max(2.0, (ymax - ymin) * pad)

        self.ax.set_xlim(min(xmin, -1) - dx, max(xmax, 1) + dx)
        self.ax.set_ylim(min(ymin, -1) - dy, max(ymax, 1) + dy)


if __name__ == "__main__":
    app = WeldApp()
    app.mainloop()
