#!/usr/bin/python3
"""Movie Mirror Sync (rsync GUI). 
Version 0.1.0

원본(SRC) 폴더의 1단계 하위 폴더들을 기준으로 다중 대상(DST) 폴더와
폴더별 미러링 동기화를 수행하는 Tkinter GUI 유틸리티.

동기화 규칙 (Per-Folder Mirror Sync):
1. SRC와 DST 모두에 존재하는 폴더: DST 폴더 내부를 SRC와 동일하게 교체 (--delete)
2. SRC에만 존재하는 폴더: DST로 신규 복제
3. DST에만 존재하는 폴더: 건드리지 않고 보존
"""

import json
import os
import platform
import shutil
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from urllib.parse import unquote, urlparse

IS_MAC = platform.system() == "Darwin"
CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "sync_movies_config.json",
)
__version__ = "0.1.0"

def resolve_smb_path(raw_path: str) -> str:
    """smb://host/share/subpath 주소를 OS에 마운트된 로컬 경로로 변환한다.

    이미 일반 로컬 경로라면 그대로 반환하며,
    마운트되어 있지 않으면 ValueError를 발생시킨다.
    """
    raw_path = raw_path.strip()
    if not raw_path.lower().startswith("smb://"):
        return raw_path

    parsed = urlparse(raw_path)
    host = (parsed.hostname or "").lower()
    parts = [p for p in unquote(parsed.path).split("/") if p]

    if not host or not parts:
        raise ValueError(
            "올바른 smb:// 형식이 아닙니다.\n"
            "예: smb://서버주소/공유폴더/하위경로"
        )

    share = parts[0]
    sub_path = os.path.join(*parts[1:]) if len(parts) > 1 else ""
    system = platform.system()

    # 1) Linux: GVFS 마운트 경로 탐색 (/run/user/<uid>/gvfs/smb-share:server=...,share=...)
    if system == "Linux":
        uid = os.getuid()
        gvfs_root = f"/run/user/{uid}/gvfs"
        if os.path.isdir(gvfs_root):
            for entry in os.listdir(gvfs_root):
                if not entry.startswith("smb-share:"):
                    continue
                low = entry.lower()
                if f"server={host}" in low and f"share={share.lower()}" in low:
                    return os.path.join(gvfs_root, entry, sub_path)

        raise ValueError(
            f"'{raw_path}' 가 아직 리눅스에 마운트되어 있지 않습니다.\n\n"
            f"파일 관리자(Nemo 등)에서 먼저 'smb://{host}/{share}' 로 접속(마운트)한 뒤 "
            f"다시 실행해 주세요."
        )

    # 2) macOS: /Volumes/<share> 또는 mount 출력으로 탐색
    if system == "Darwin":
        vol_candidate = os.path.join("/Volumes", share, sub_path)
        if os.path.ismount(os.path.join("/Volumes", share)):
            return vol_candidate

        try:
            out = subprocess.check_output(
                ["mount"], text=True, stderr=subprocess.DEVNULL
            )
            for line in out.splitlines():
                if "smbfs" not in line.lower():
                    continue
                low = line.lower()
                if f"@{host}/{share.lower()}" in low or f"//{host}/{share.lower()}" in low:
                    if " on " in line:
                        mnt_point = line.split(" on ", 1)[1].split(" (", 1)[0].strip()
                        return os.path.join(mnt_point, sub_path)
        except Exception:
            pass

        raise ValueError(
            f"'{raw_path}' 가 아직 macOS에 마운트되어 있지 않습니다.\n\n"
            f"Finder에서 Cmd+K 를 눌러 'smb://{host}/{share}' 에 먼저 연결한 뒤 "
            f"다시 실행해 주세요."
        )

    raise ValueError("현재 OS에서는 smb:// 자동 경로 변환을 지원하지 않습니다.")


def is_smb_or_gvfs(raw_path: str, resolved_path: str) -> bool:
    """SMB 주소이거나 Linux GVFS / macOS /Volumes 마운트인지 판별한다."""
    if raw_path.strip().lower().startswith("smb://"):
        return True
    norm = resolved_path.replace("\\", "/").lower()
    return "/gvfs/smb-share:" in norm or (IS_MAC and norm.startswith("/volumes/"))


class SyncMoviesGUI:
    """폴더별 다중 대상 rsync 미러링 동기화 GUI 클래스."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"Movie Mirror Sync (rsync GUI) v{__version__}")
        self.root.geometry("760x620")
        self.root.minsize(640, 500)

        self.process: subprocess.Popen | None = None
        self.running = False

        self.src_var = tk.StringVar()
        self.dst_entry_var = tk.StringVar()
        self.dst_targets: list[str] = []
        self.delete_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="대기 중")

        self._build_ui()
        self.load_config()

    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        # --- 경로 설정 영역 ---
        frame_paths = ttk.LabelFrame(
            self.root, text="폴더 설정 (로컬 경로 또는 smb://서버/공유폴더)"
        )
        frame_paths.pack(fill="x", **pad)
        frame_paths.columnconfigure(1, weight=1)

        ttk.Label(frame_paths, text="원본 (SRC):").grid(
            row=0, column=0, sticky="w", padx=8, pady=6
        )
        ttk.Entry(frame_paths, textvariable=self.src_var).grid(
            row=0, column=1, sticky="ew", padx=4, pady=6
        )
        ttk.Button(frame_paths, text="찾아보기...", command=self.browse_src).grid(
            row=0, column=2, padx=8, pady=6
        )

        ttk.Label(frame_paths, text="대상 추가 (DST):").grid(
            row=1, column=0, sticky="w", padx=8, pady=6
        )
        ttk.Entry(frame_paths, textvariable=self.dst_entry_var).grid(
            row=1, column=1, sticky="ew", padx=4, pady=6
        )

        dst_btn_box = ttk.Frame(frame_paths)
        dst_btn_box.grid(row=1, column=2, padx=8, pady=6)
        ttk.Button(dst_btn_box, text="찾아보기...", command=self.browse_dst).pack(
            side="left", padx=(0, 4)
        )
        ttk.Button(dst_btn_box, text="추가", command=self.add_dst).pack(side="left")

        ttk.Label(frame_paths, text="대상 목록:").grid(
            row=2, column=0, sticky="nw", padx=8, pady=4
        )
        self.dst_listbox = tk.Listbox(
            frame_paths, height=4, selectmode=tk.EXTENDED
        )
        self.dst_listbox.grid(row=2, column=1, sticky="ew", padx=4, pady=4)
        ttk.Button(
            frame_paths, text="선택 삭제", command=self.remove_selected_dst
        ).grid(row=2, column=2, sticky="n", padx=8, pady=4)

        # --- 옵션 영역 ---
        frame_opts = ttk.Frame(self.root)
        frame_opts.pack(fill="x", padx=10, pady=2)

        ttk.Checkbutton(
            frame_opts,
            text="폴더별 교체 사용 (--delete: SRC에 있는 폴더 내부만 교체, DST 전용 폴더는 보존)",
            variable=self.delete_var,
        ).pack(side="left")

        # --- 실행 버튼 영역 ---
        frame_btns = ttk.Frame(self.root)
        frame_btns.pack(fill="x", **pad)

        self.btn_dry = ttk.Button(
            frame_btns,
            text="1. 미리보기 (Dry-Run)",
            command=lambda: self.start_sync(dry_run=True),
        )
        self.btn_dry.pack(side="left", padx=(0, 8))

        self.btn_run = ttk.Button(
            frame_btns,
            text="2. 실제 동기화 실행",
            command=lambda: self.start_sync(dry_run=False),
        )
        self.btn_run.pack(side="left", padx=(0, 8))

        self.btn_stop = ttk.Button(
            frame_btns, text="중단", command=self.stop_sync, state="disabled"
        )
        self.btn_stop.pack(side="left")

        ttk.Button(frame_btns, text="로그 지우기", command=self.clear_log).pack(
            side="right"
        )

        # --- 하단 상태바 (expand=True인 로그 창보다 반드시 먼저 pack) ---
        status_bar = ttk.Label(
            self.root,
            textvariable=self.status_var,
            relief="sunken",
            anchor="w",
            padding=(8, 4),
        )
        status_bar.pack(fill="x", side="bottom")

        # --- 로그 출력 영역 ---
        frame_log = ttk.LabelFrame(self.root, text="실행 로그")
        frame_log.pack(fill="both", expand=True, **pad)

        self.log_box = scrolledtext.ScrolledText(
            frame_log, wrap="word", font=("monospace", 9)
        )
        self.log_box.pack(fill="both", expand=True, padx=6, pady=6)

    def browse_src(self):
        cur = self.src_var.get().strip()
        init = cur if os.path.isdir(cur) else os.path.expanduser("~")
        path = filedialog.askdirectory(title="원본 영화 폴더 선택", initialdir=init)
        if path:
            self.src_var.set(path)
            self.save_config()

    def browse_dst(self):
        default_dir = "/Volumes" if os.path.isdir("/Volumes") else "/media"
        path = filedialog.askdirectory(
            title="대상 폴더 (NAS / USB / 내부 하드) 선택",
            initialdir=self.dst_entry_var.get().strip() or default_dir,
        )
        if path:
            self.dst_entry_var.set(path)

    def add_dst(self):
        raw = self.dst_entry_var.get().strip()
        if not raw:
            return
        if raw in self.dst_targets:
            messagebox.showinfo("중복 경로", "이미 대상 목록에 추가된 경로입니다.")
            return
        self.dst_targets.append(raw)
        self.dst_listbox.insert(tk.END, raw)
        self.dst_entry_var.set("")
        self.save_config()

    def remove_selected_dst(self):
        selected = list(self.dst_listbox.curselection())
        if not selected:
            return
        for idx in reversed(selected):
            self.dst_listbox.delete(idx)
            del self.dst_targets[idx]
        self.save_config()

    def clear_log(self):
        self.log_box.delete("1.0", tk.END)

    def append_log(self, text: str):
        self.log_box.insert(tk.END, text)
        self.log_box.see(tk.END)

    def set_running_state(self, is_running: bool):
        self.running = is_running
        state_btn = "disabled" if is_running else "normal"
        self.btn_dry.config(state=state_btn)
        self.btn_run.config(state=state_btn)
        self.btn_stop.config(state="normal" if is_running else "disabled")

    def start_sync(self, dry_run: bool):
        if self.running:
            return

        src_raw = self.src_var.get().strip()
        if not src_raw:
            messagebox.showwarning("경로 누락", "원본(SRC) 폴더를 선택하거나 입력해 주세요.")
            return

        targets = list(self.dst_targets)
        pending = self.dst_entry_var.get().strip()
        if not targets and pending:
            targets = [pending]

        if not targets:
            messagebox.showwarning("대상 누락", "최소 1개 이상의 대상(DST) 폴더를 추가해 주세요.")
            return

        try:
            src_resolved = resolve_smb_path(src_raw)
        except Exception as e:
            messagebox.showwarning("SRC SMB 마운트 오류", str(e))
            return

        if not os.path.isdir(src_resolved):
            messagebox.showerror("오류", f"원본 폴더를 찾을 수 없습니다:\n{src_resolved}")
            return

        try:
            entries = sorted(os.listdir(src_resolved))
        except Exception as e:
            messagebox.showerror("오류", f"원본 폴더를 읽을 수 없습니다:\n{e}")
            return

        src_folders = [
            name for name in entries
            if os.path.isdir(os.path.join(src_resolved, name))
        ]
        src_is_smb = is_smb_or_gvfs(src_raw, src_resolved)

        resolved_summary: list[str] = []
        jobs: list[tuple[str, str, list[str]]] = []
        skipped_dsts: list[str] = []

        for dst_raw in targets:
            try:
                dst_resolved = resolve_smb_path(dst_raw)
            except Exception as e:
                skipped_dsts.append(f"- {dst_raw}\n  사유: {e}")
                continue

            if os.path.abspath(src_resolved) == os.path.abspath(dst_resolved):
                skipped_dsts.append(f"- {dst_raw}\n  사유: 원본(SRC)과 같은 폴더입니다.")
                continue

            dst_is_smb = is_smb_or_gvfs(dst_raw, dst_resolved)
            use_smb_opts = src_is_smb or dst_is_smb
            mode_label = "SAMBA/GVFS 안전 모드" if use_smb_opts else "로컬/외장 HDD 모드"

            if use_smb_opts:
                base_opts = [
                    "rsync", "-rhv", "--size-only", "--progress",
                    "--partial", "--inplace", "--timeout=60",
                    "--no-perms", "--no-owner", "--no-group",
                    "--no-times", "--omit-dir-times",
                    "--chmod=ugo=rwX",
                    "--exclude=.DS_Store", "--exclude=Thumbs.db",
                ]
            else:
                base_opts = [
                    "rsync", "-rthv", "--progress", "--modify-window=1",
                    "--no-perms", "--no-owner", "--no-group",
                    "--exclude=.DS_Store", "--exclude=Thumbs.db",
                ]

            if dry_run:
                base_opts.append("--dry-run")

            resolved_summary.append(f"• {dst_resolved} [{mode_label}]")

            for folder in src_folders:
                s_dir = os.path.join(src_resolved, folder).rstrip("/") + "/"
                d_dir = os.path.join(dst_resolved, folder).rstrip("/") + "/"
                exists_in_dst = os.path.isdir(d_dir)

                opts = list(base_opts)
                if exists_in_dst and self.delete_var.get():
                    opts.extend(["--delete", "--delete-delay"])
                    action = "교체(--delete)"
                else:
                    action = "신규 복제" if not exists_in_dst else "업데이트"

                jobs.append((f"{dst_resolved} | {folder}", action, opts + [s_dir, d_dir]))

        if not jobs:
            msg = "실행할 수 있는 대상(DST) 폴더가 없습니다."
            if skipped_dsts:
                msg += "\n\n건너뛴 대상:\n" + "\n".join(skipped_dsts)
            messagebox.showwarning("실행 불가", msg)
            return

        if not dry_run:
            summary_txt = "\n".join(resolved_summary)
            skip_txt = (
                "\n\n건너뛸 대상:\n" + "\n".join(skipped_dsts)
                if skipped_dsts
                else ""
            )
            ok = messagebox.askyesno(
                "다중 대상 동기화 확인",
                f"원본: {src_resolved}\n"
                f"원본 폴더 수: {len(src_folders)}개 (DST 전용 폴더는 보존)\n\n"
                f"대상 목록 ({len(resolved_summary)}곳):\n{summary_txt}{skip_txt}\n\n"
                f"계속 진행하시겠습니까?",
            )
            if not ok:
                return

        self.save_config()
        self.set_running_state(True)

        tag = "미리보기(Dry-Run)" if dry_run else "실제 다중 동기화"
        self.status_var.set(
            f"{tag} 진행 중... (대상 {len(resolved_summary)}곳 / 작업 {len(jobs)}건)"
        )
        self.append_log(
            f"\n=== [v{__version__}|{tag}] 시작 (대상 {len(resolved_summary)}곳) ===\n"
        )
        for s in skipped_dsts:
            self.append_log(f"[건너뜀] {s}\n")

        thread = threading.Thread(
            target=self._run_rsync_jobs, args=(jobs, tag), daemon=True
        )
        thread.start()

    def _run_rsync_jobs(self, jobs: list[tuple[str, str, list[str]]], tag: str):
        """백그라운드 스레드에서 폴더별 rsync 명령들을 순차 실행하고 실패 시 재시도한다."""
        retry_codes = {10, 11, 12, 23, 30, 35}
        max_retries = 2

        try:
            total = len(jobs)
            for idx, (label, action, cmd) in enumerate(jobs, start=1):
                if not self.running:
                    break

                attempt = 0
                while self.running:
                    attempt += 1
                    suffix = (
                        f" (재시도 {attempt - 1}/{max_retries})"
                        if attempt > 1
                        else ""
                    )
                    self.root.after(
                        0,
                        self.append_log,
                        f"\n--- [{idx}/{total}] {label} ({action}){suffix} ---\n",
                    )
                    self.root.after(
                        0,
                        self.status_var.set,
                        f"{tag} [{idx}/{total}] {label}{suffix}...",
                    )

                    self.process = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                    )
                    if self.process.stdout:
                        for line in self.process.stdout:
                            self.root.after(0, self.append_log, line)

                    rc = self.process.wait()
                    if rc == 0:
                        break

                    if rc in retry_codes and attempt <= max_retries and self.running:
                        self.root.after(
                            0,
                            self.append_log,
                            f"[재시도 대기] '{label}' 종료 코드 {rc} - 5초 후 다시 시도합니다...\n",
                        )
                        time.sleep(5)
                        continue

                    self.root.after(
                        0,
                        self.append_log,
                        f"[경고] '{label}' 최종 실패 (종료 코드: {rc})\n",
                    )
                    break

            if self.running:
                self.root.after(
                    0, self.append_log, f"\n=== [{tag}] 전체 완료! ===\n"
                )
                self.root.after(0, self.status_var.set, f"{tag} 완료")
        except FileNotFoundError:
            self.root.after(
                0, self.append_log, "오류: rsync 명령어를 찾을 수 없습니다.\n"
            )
            self.root.after(0, self.status_var.set, "오류: rsync 없음")
        except Exception as e:
            self.root.after(0, self.append_log, f"예외 발생: {e}\n")
            self.root.after(0, self.status_var.set, "오류 발생")
        finally:
            self.process = None
            self.root.after(0, self.set_running_state, False)

    def stop_sync(self):
        if self.process and self.process.poll() is None:
            self.running = False
            self.process.terminate()
            self.append_log("\n[사용자 요청으로 작업을 중단했습니다.]\n")
            self.status_var.set("중단됨")

    def load_config(self):
        if not os.path.isfile(CONFIG_PATH):
            return
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)

            src = data.get("src", "")
            if src:
                self.src_var.set(src)

            self.dst_targets = list(data.get("dst_targets", []))
            self.dst_listbox.delete(0, tk.END)
            for path in self.dst_targets:
                self.dst_listbox.insert(tk.END, path)

            if "delete_mode" in data:
                self.delete_var.set(bool(data["delete_mode"]))
        except Exception as e:
            self.append_log(f"[설정 불러오기 오류] {e}\n")

    def save_config(self):
        data = {
            "src": self.src_var.get().strip(),
            "dst_targets": self.dst_targets,
            "delete_mode": self.delete_var.get(),
        }
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.append_log(f"[설정 저장 오류] {e}\n")


if __name__ == "__main__":
    root = tk.Tk()
    app = SyncMoviesGUI(root)
    root.update_idletasks()
    root.lift()
    root.after(
        100,
        lambda: root.geometry(f"{root.winfo_width() + 1}x{root.winfo_height()}"),
    )
    root.mainloop()