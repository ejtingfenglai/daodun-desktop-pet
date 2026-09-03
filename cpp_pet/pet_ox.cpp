// ============================================================
// 刀盾狗桌宠 C++ 版 (Win32 + GDI+)
// 功能对齐 Python v41 (desktop_pet.py, 799 行)
//   - 无边框透明置顶窗口 300x200 (zoom 0.3~3.0)
//   - 精灵图集懒加载 / 常驻动作缓存 / 单次动作播完释放
//   - idle/idle_breath 4:1 随机待机
//   - 闲置30s -> drowsy x2 -> sleep(循环后60%段)
//   - 睡眠单击唤醒 -> 2~6s 后随机动作
//   - 长按400ms -> happy/happy2 随机循环
//   - 拖拽 walk_left/walk_right 跟随
//   - 单击 slash2:slash:click_action = 4:1:1
//   - 双击 twerk
//   - 右键菜单: 关机/重启/切换动作/巡逻/乱跑/缩放/退出/取消
//   - 巡逻: 50ms/tick 步进4px, 2.5~5s随机换向, 边缘反弹
//   - 乱跑: 动画x3.0 移动x3.5, 15~40 tick换向
// ============================================================
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
// WIN32_LEAN_AND_MEAN 会裁掉 PROPID 等定义，GDI+ 需要它
typedef DWORD PROPID;
#include <gdiplus.h>
#include <shellapi.h>
#include <shlwapi.h>
#include <string>
#include <map>
#include <vector>
#include <random>
#include <functional>
#include <memory>
#include <algorithm>
#include <windowsx.h>
#include <objidl.h>   // CreateStreamOnHGlobal
#include <mmsystem.h> // timeBeginPeriod/timeEndPeriod（高精度帧节拍）
#include <thread>
#include <atomic>
#include <mutex>
#include <condition_variable>
#include <queue>
#include <sstream>

#pragma comment(lib, "gdiplus.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "winmm.lib")

// ---------------- 常量（与 v41 一致） ----------------
static const int    WND_H_BASE   = 200;     // 窗口高
static const int    WIDTH        = 300;     // 窗口宽
static const int    IDLE_TIMEOUT = 30000;   // 闲置犯困 30s
static const UINT   LONG_PRESS   = 400;     // 长按阈值 ms
static const UINT   CLICK_DELAY  = 220;     // 单击/双击去抖 ms
static const int    DRAG_THRESHOLD = 5;
static const int    ORIG_FRAME_W = 600;
static const int    ORIG_FRAME_H = 400;
// 帧存储尺度下限/默认值：zoom=1 时窗口 300x200，画面按 600x400 画布裁切（如 idle 帧 330x226），
// 绘制时 sx=300/600=0.5 本来就对原生帧做 2x 下采样。因此帧按 0.5 倍存储 = 默认尺寸 1:1 像素，
// 画质与之前完全一致，而每帧内存降到 1/4（idle 约 36MB -> 9MB），保证整体内存低于 Python 版。
// 缩放放大时此尺度自动升高（0.5*zoom，封顶 1.0），见 TargetStoreScale / 缩放感知重解码。
// 帧存储尺度下限/默认值见 Sequence::store_scale（=0.5）。

static const double FRANTIC_ANIM_SPEED = 3.0;
static const double FRANTIC_MOVE_SPEED = 3.5;
static const int    FRANTIC_TURN_MIN = 15;
static const int    FRANTIC_TURN_MAX = 40;

// 常驻动作（不释放帧）：idle/sleep 高频、walk_left/right 是巡逻/拖拽核心交互，
// 常驻避免反复解码造成的卡顿。其余动作由 GcStale 延迟回收，兼顾内存。
static bool IsResident(const std::wstring& k) {
    return k == L"idle" || k == L"idle_breath" || k == L"sleep" ||
           k == L"walk_left" || k == L"walk_right";
}

// ---------------- 工具 ----------------
static std::mt19937& Rng() {
    static std::mt19937 g((unsigned)GetTickCount64());
    return g;
}
static int RandInt(int lo, int hi) {
    if (hi <= lo) return lo;
    std::uniform_int_distribution<int> d(lo, hi);
    return d(Rng());
}
template<typename T>
static const T& RandChoice(const std::vector<T>& v) {
    return v[RandInt(0, (int)v.size() - 1)];
}
static std::wstring ExeDir() {
    wchar_t buf[MAX_PATH]{};
    GetModuleFileNameW(nullptr, buf, MAX_PATH);
    PathRemoveFileSpecW(buf);
    return buf;
}

// ---------------- JSON 极简解析（只解析 index.json 这种扁平结构） ----------------
struct ActionMeta {
    std::wstring action;
    double   fps = 24;
    int      frames = 0;
    POINT    crop_offset{0,0};
    SIZE     cell_size{ORIG_FRAME_W, ORIG_FRAME_H};
    int      atlas_cols = 1, atlas_rows = 1;
    bool     flip = false;
    std::wstring source;      // 镜像源动作名（可空）
};

// 从 JSON 文本提取某动作对象里的整数字段/浮点字段
struct JsonView {
    const std::wstring& s; size_t pos;
    // 在 [pos, end) 中找 "key": value
    bool findKey(const wchar_t* key) {
        std::wstring pat = L"\"" + std::wstring(key) + L"\"";
        size_t p = s.find(pat, pos);
        if (p == std::wstring::npos) return false;
        p = s.find(L':', p + pat.size());
        pos = (p == std::wstring::npos) ? s.size() : p + 1;
        return p != std::wstring::npos;
    }
    double num() {
        // 跳过前导的空白/逗号/括号等非数字字符（修复：连续解析 [a, b] 时
        // 第二个数前面是逗号，旧实现直接 wcstod(',') 返回 0）
        while (pos < s.size() && !(iswdigit(s[pos]) || s[pos]==L'-' || s[pos]==L'+' || s[pos]==L'.')) pos++;
        size_t e = pos;
        while (e < s.size() && (iswdigit(s[e]) || s[e]==L'-' || s[e]==L'+' || s[e]==L'.' || s[e]==L'e')) e++;
        if (pos == e) return 0.0;   // 没找到数字，避免死循环
        double v = wcstod(s.c_str()+pos, nullptr);
        pos = e;
        return v;
    }
};

// ---------------- 序列（对应 python 的 sequences dict） ----------------
struct Sequence {
    ActionMeta meta;
    std::wstring atlas_path;
    std::wstring res_name;   // exe 内嵌资源名
    bool mirror = false;      // flip && source
    bool resident = false;
    // ---- 帧缓存共享（左右走复用同一份帧，绘制时水平镜像，省 ~8MB 常驻内存）----
    std::wstring src_key;     // 非空：本序列不存帧，绘制时取该序列的帧
    bool mirror_draw = false; // 取 src 帧时要水平镜像显示（walk_right）
    // ---- 异步解码状态（跨线程：UI 线程写 LOADING/读状态，后台线程写 READY/读状态）----
    enum class LS { UNLOADED, LOADING, READY, FAILED };
    std::atomic<LS> load_state{LS::UNLOADED};
    std::atomic<int> ready_frames{0};  // 已解码完成的帧数（UI 只访问 [0, ready_frames)）
    std::atomic<bool> loaded{false};   // 后台线程是否已全量解码完成
    LONGLONG last_use = 0;    // 最近一次播放的时间戳（GetTickCount64），用于延迟释放
    std::vector<std::unique_ptr<Gdiplus::Bitmap>> frames;  // 提取后的帧（装入后不再 resize）
    int frame_w = 0, frame_h = 0;   // cell 尺寸（原生，用于图集裁切起点与绘制目标尺寸）
    // ---- 缩放感知存储：帧按 store_scale 缩放存放 = 上屏 1:1 像素基准（见 TargetStoreScale）。
    //      zoom=1 → 0.5（默认档，内存 1/4 不变）；zoom=2 及以上 → 1.0（原生像素 1:1，
    //      放大档自动高清）；zoom<1 → 0.5（下限）。仅在需要时才占用高清内存。----
    double store_scale = 0.5;
    int store_w = 0, store_h = 0;   // 帧实际存储位图尺寸（= frame_w*store_scale）
    // ---- 重解码（缩放感知）缓冲：后台线程只写 rframes，UI 在 redecode_done 后一次性换入 frames。
    //      保证「缩放期间继续用旧帧播放、不撕裂、不卡 UI」，并避免各档内存峰值失控。----
    std::atomic<bool> redecode_req{false};   // UI 置位申请重解码；UI 在消费(swap)后清零
    std::atomic<bool> redecode_done{false};  // 后台：rframes 已全部解码，UI 可换入
    std::vector<std::unique_ptr<Gdiplus::Bitmap>> rframes;  // 重解码临时帧
};

// 素材以 ld -b binary 方案嵌入（绕开 windres/ld 大 rsrc 节的 rawptr bug）：
// assets_data.o 提供 _binary_assets_blob_bin_start/end 符号，assets_manifest.h 提供偏移清单
#include "assets_manifest.h"
extern "C" const unsigned char _binary_assets_blob_bin_start[];
extern "C" const unsigned char _binary_assets_blob_bin_end[];

// 从内嵌 blob 中加载素材文件（按 manifest 中的名字查找）
static bool LoadEmbeddedFile(const wchar_t* name, std::vector<BYTE>& out) {
    const BYTE* base = _binary_assets_blob_bin_start;
    for (size_t i = 0; i < kAssetCount; i++) {
        if (wcscmp(kAssets[i].name, name) == 0) {
            out.assign(base + kAssets[i].offset,
                       base + kAssets[i].offset + kAssets[i].size);
            return true;
        }
    }
    return false;
}

// GDI+ 流对象包装内存数据
struct MemoryStream : IStream {
    LONG ref = 1;
    std::vector<BYTE> buf;   // 持有数据副本
    SIZE_T pos = 0;
    explicit MemoryStream(std::vector<BYTE>&& b) : buf(std::move(b)) {}
    // IUnknown
    ULONG STDMETHODCALLTYPE AddRef() override { return ++ref; }
    ULONG STDMETHODCALLTYPE Release() override { if (--ref == 0) { delete this; return 0; } return ref; }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** pp) override {
        if (!pp) return E_POINTER;
        static const GUID kIID_IUnknown            = {0x00000000,0x0000,0x0000,{0xC0,0x00,0x00,0x00,0x00,0x00,0x00,0x46}};
        static const GUID kIID_ISequentialStream   = {0x0C733A30,0x2A1C,0x11CE,{0xAD,0xE5,0x00,0xAA,0x00,0x44,0x77,0x3D}};
        static const GUID kIID_IStream             = {0x0000000C,0x0000,0x0000,{0xC0,0x00,0x00,0x00,0x00,0x00,0x00,0x46}};
        if (riid == kIID_IUnknown || riid == kIID_IStream || riid == kIID_ISequentialStream)
            { *pp = (IStream*)this; AddRef(); return S_OK; }
        *pp = nullptr; return E_NOINTERFACE;
    }
    // ISequentialStream
    HRESULT STDMETHODCALLTYPE Read(void* pv, ULONG cb, ULONG* read) override {
        ULONG n = (ULONG)std::min<SIZE_T>(cb, (SIZE_T)(buf.size() - pos));
        memcpy(pv, buf.data() + pos, n); pos += n;
        if (read) *read = n;
        return n == cb ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE Write(const void*, ULONG, ULONG*) override { return STG_E_CANTSAVE; }
    // IStream
    HRESULT STDMETHODCALLTYPE Seek(LARGE_INTEGER move, DWORD origin, ULARGE_INTEGER* np) override {
        LONGLONG target;
        switch (origin) {
        case STREAM_SEEK_SET: target = move.QuadPart; break;
        case STREAM_SEEK_CUR: target = (LONGLONG)pos + move.QuadPart; break;
        default:              target = (LONGLONG)buf.size() + move.QuadPart; break;
        }
        if (target < 0) return STG_E_INVALIDPOINTER;
        pos = (SIZE_T)target;
        if (np) { np->QuadPart = pos; }
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE SetSize(ULARGE_INTEGER) override { return STG_E_MEDIUMFULL; }
    HRESULT STDMETHODCALLTYPE CopyTo(IStream*, ULARGE_INTEGER, ULARGE_INTEGER*, ULARGE_INTEGER*) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE Commit(DWORD) override { return S_OK; }
    HRESULT STDMETHODCALLTYPE Revert() override { return S_OK; }
    HRESULT STDMETHODCALLTYPE LockRegion(ULARGE_INTEGER, ULARGE_INTEGER, DWORD) override { return S_OK; }
    HRESULT STDMETHODCALLTYPE UnlockRegion(ULARGE_INTEGER, ULARGE_INTEGER, DWORD) override { return S_OK; }
    HRESULT STDMETHODCALLTYPE Stat(STATSTG* stg, DWORD) override {
        if (!stg) return STG_E_INVALIDPOINTER;
        ZeroMemory(stg, sizeof(*stg));
        stg->cbSize.QuadPart = buf.size();
        stg->type = STGTY_STREAM;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Clone(IStream**) override { return E_NOTIMPL; }
};

// 加载图集：优先从 exe 内嵌资源读；找不到再回退到磁盘文件
// 用系统官方的 CreateStreamOnHGlobal（而非自制 IStream），
// 排除自制流实现细节导致 GDI+ 解码异常的可能。
static Gdiplus::Bitmap* LoadAtlasBitmap(const wchar_t* res_name,
                                        const std::wstring& fallback_path) {
    std::vector<BYTE> bytes;
    if (LoadEmbeddedFile(res_name, bytes)) {
        void* hmem = GlobalAlloc(GMEM_MOVEABLE, bytes.size());
        if (hmem) {
            void* p = GlobalLock(hmem);
            memcpy(p, bytes.data(), bytes.size());
            GlobalUnlock(hmem);
            IStream* stream = nullptr;
            if (CreateStreamOnHGlobal(hmem, TRUE, &stream) == S_OK && stream) {
                auto* tmp = Gdiplus::Bitmap::FromStream(stream);
                // Clone 独立副本，之后流可以释放
                Gdiplus::Bitmap* bmp = nullptr;
                if (tmp && tmp->GetLastStatus() == Gdiplus::Ok)
                    bmp = (Gdiplus::Bitmap*)tmp->Clone();
                delete tmp;
                stream->Release();
                if (bmp && bmp->GetLastStatus() == Gdiplus::Ok) return bmp;
                delete bmp;
            } else {
                GlobalFree(hmem);
            }
        }
    }
    return Gdiplus::Bitmap::FromFile(fallback_path.c_str());
}

class PetApp;

// ---------------- 主窗口 ----------------
class PetWindow {
public:
    PetWindow(const std::wstring& assets, double zoom)
        : assets_dir_(assets), zoom_(zoom) {
        zoom_ = std::min(3.0, std::max(0.3, zoom));
        LoadIndex();
        // 后台解码线程在 LoadIndex 之后启动，确保 GoIdle 的异步解码能入队
        decode_thread_ = std::thread(&PetWindow::DecodeLoop, this);
        CreateWnd();
        GoIdle();   // SetAction 内部会按动画 fps 设置帧定时器，无需额外操作
        SetTimer(hwnd_, TIMER_GC, 6000, nullptr);   // 延迟释放回收器
#ifdef PET_SELFTEST
        RunSelfTestMirror();
        RunSelfTestClarity();
#endif
    }

    ~PetWindow() {
        {
            std::lock_guard<std::mutex> lk(job_mtx_);
            quit_ = true;
        }
        job_cv_.notify_all();
        if (decode_thread_.joinable()) decode_thread_.join();   // 等后台解码收尾
    }

    HWND hwnd() const { return hwnd_; }

#ifdef PET_SELFTEST
    // 自检：把 walk_left / walk_right 首帧写 raw，供外部逐像素验证互为镜像
    void RunSelfTestMirror() {
        EnsureLoadedAsync(L"walk_left");
        EnsureLoadedAsync(L"walk_right");
        Sleep(200);   // 等首帧就绪 + 后台开始续解
        Sequence* wl = sequences_[L"walk_left"].get();
        Sequence* wr = sequences_[L"walk_right"].get();
        Gdiplus::Bitmap* a = FrameAt(wl, 0);
        Gdiplus::Bitmap* b = FrameAt(wr, 0);
        SaveRaw(a, L"selftest_left.raw");
        SaveRaw(b, L"selftest_right.raw");
        SaveRaw(nullptr, L"selftest_done.raw");   // 标记文件
        // 元数据输出
        std::wstring info =
            L"wl.src_key=[" + wl->src_key + L"] wl.mirror_draw=" +
            (wl->mirror_draw ? L"1" : L"0") + L" wl.res_name=[" + wl->res_name + L"]\r\n" +
            L"wr.src_key=[" + wr->src_key + L"] wr.mirror_draw=" +
            (wr->mirror_draw ? L"1" : L"0") + L" wr.res_name=[" + wr->res_name + L"]\r\n" +
            L"wr.meta.frames=" + std::to_wstring(wr->meta.frames) +
            L" wl.frames.size=" + std::to_wstring((int)wl->frames.size()) + L"\r\n";
        HANDLE h = CreateFileW(L"selftest_meta.txt", GENERIC_WRITE, 0, nullptr,
                               CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h != INVALID_HANDLE_VALUE) {
            DWORD w2 = 0;
            WriteFile(h, info.data(), (DWORD)(info.size() * sizeof(wchar_t)), &w2, nullptr);
            CloseHandle(h);
        }
    }
    // 自检B：缩放感知清晰度。默认 zoom=1（store 0.5）与 zoom=2（store 1.0）下
    // 各 dump idle 首帧 store 位图，供外部 Laplacian σ² 对比（验证 Bicubic 下采样 + 高清重解码）。
    void RunSelfTestClarity() {
        EnsureLoadedAsync(L"idle");
        for (int i = 0; i < 400 && ReadyCount(sequences_[L"idle"].get()) < 2; i++) Sleep(5);
        Sequence* idle = SrcSeq(sequences_[L"idle"].get());
        SaveRaw(FrameAt(idle, 0), L"st_clarity_idle_z1.raw");
        int z1w = idle->store_w, z1h = idle->store_h;   double z1s = idle->store_scale;
        // 模拟用户放大到 2.0× → 触发缩放感知重解码（store 0.5 → 1.0）
        zoom_ = 2.0;
        RequestRedecodeForScale();
        for (int i = 0; i < 500 && !idle->redecode_done.load(std::memory_order_acquire); i++)
            Sleep(5);
        SyncRedecodeSwap();
        SaveRaw(FrameAt(idle, 0), L"st_clarity_idle_z2.raw");
        std::wstring info =
            L"idle_z1_store=" + std::to_wstring(z1w) + L"x" + std::to_wstring(z1h) +
            L" scale=" + std::to_wstring(z1s) + L"\r\n" +
            L"idle_z2_store=" + std::to_wstring(idle->store_w) + L"x" + std::to_wstring(idle->store_h) +
            L" scale=" + std::to_wstring(idle->store_scale) + L"\r\n";
        HANDLE h = CreateFileW(L"st_clarity_meta.txt", GENERIC_WRITE, 0, nullptr,
                               CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h != INVALID_HANDLE_VALUE) {
            DWORD w2 = 0;
            WriteFile(h, info.data(), (DWORD)(info.size() * sizeof(wchar_t)), &w2, nullptr);
            CloseHandle(h);
        }
    }
    static void SaveRaw(Gdiplus::Bitmap* bmp, const wchar_t* path) {
        if (!bmp) { return; }
        Gdiplus::BitmapData bd{};
        Gdiplus::Rect rc(0, 0, (INT)bmp->GetWidth(), (INT)bmp->GetHeight());
        if (bmp->LockBits(&rc, Gdiplus::ImageLockModeRead,
                          PixelFormat32bppARGB, &bd) != Gdiplus::Ok)
            return;
        HANDLE h = CreateFileW(path, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                               FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h != INVALID_HANDLE_VALUE) {
            DWORD written = 0;
            WriteFile(h, bd.Scan0, (DWORD)(bd.Stride * bd.Height), &written, nullptr);
            CloseHandle(h);
        }
        bmp->UnlockBits(&bd);
    }
#endif

private:
    enum {
        TIMER_FRAME   = 1,
        TIMER_LONGPRESS = 2,
        TIMER_CLICK   = 3,
        TIMER_IDLE    = 4,
        TIMER_RANDOM  = 5,
        TIMER_PATROL  = 6,
        TIMER_GC      = 7,   // 延迟释放非经常驻序列（防卡顿，见 GcStale）
    };

    // ---------- 资源加载 ----------
    void LoadIndex() {
        // 优先读 exe 内嵌的 index.json；否则回退磁盘（开发模式）
        std::string utf8;
        std::vector<BYTE> embedded;
        if (LoadEmbeddedFile(L"index_json", embedded)) {
            utf8.assign((const char*)embedded.data(), embedded.size());
        } else {
            std::wstring idx = assets_dir_ + L"\\index.json";
            HANDLE h = CreateFileW(idx.c_str(), GENERIC_READ, FILE_SHARE_READ,
                                   nullptr, OPEN_EXISTING, 0, nullptr);
            if (h == INVALID_HANDLE_VALUE) { MessageBoxW(nullptr, (L"找不到 " + idx).c_str(), L"错误", MB_ICONERROR); ExitProcess(1); }
            DWORD hi = 0, lo = GetFileSize(h, &hi);
            utf8.resize(lo, '\0');
            ReadFile(h, &utf8[0], lo, &lo, nullptr);
            CloseHandle(h);
            utf8.resize(lo);
        }
        std::wstring text;
        int wl = MultiByteToWideChar(CP_UTF8, 0, utf8.data(), (int)utf8.size(), nullptr, 0);
        text.resize(wl);
        MultiByteToWideChar(CP_UTF8, 0, utf8.data(), wl, &text[0], wl);

        static const wchar_t* names[] = {
            L"idle", L"idle_breath", L"drowsy", L"sleep", L"happy", L"happy2",
            L"random_action", L"slash", L"slash2", L"click_action",
            L"twerk", L"walk_left", L"walk_right" };
        for (auto* name : names) {
            size_t keypos = text.find(std::wstring(L"\"") + name + L"\"");
            if (keypos == std::wstring::npos) continue;
            JsonView v{text, keypos};
            ActionMeta m; m.action = name;
            if (v.findKey(L"fps"))          m.fps = v.num();
            if (v.findKey(L"frames"))       m.frames = (int)v.num();
            if (v.findKey(L"crop_offset")) {
                v.pos = text.find(L'[', v.pos);
                m.crop_offset.x = (int)v.num();
                m.crop_offset.y = (int)v.num();
            }
            if (v.findKey(L"cell_size")) {
                v.pos = text.find(L'[', v.pos);
                m.cell_size.cx = (int)v.num();
                m.cell_size.cy = (int)v.num();
            }
            if (v.findKey(L"atlas_cols"))   m.atlas_cols = (int)v.num();
            if (v.findKey(L"atlas_rows"))   m.atlas_rows = (int)v.num();
            if (v.findKey(L"flip")) {
                // JSON 里是布尔 true/false（不是数字 1/0）！
                // 旧实现 v.num() 只能读数字，把 true 读成 0 → walk_right 的
                // flip 一直被当成 false → 镜像从未生效 → 左右走画面完全相同。
                size_t p = v.pos;
                while (p < text.size() && iswspace(text[p])) p++;
                m.flip = (p < text.size() && (text[p] == L't' || text[p] == L'1'));
            }
            // source 字段（可选）：只在当前动作的 { } 对象范围内找，防止
            // 越过条目边界把后面动作（如 walk_right）的 source 误认给本动作。
            size_t obj_start = text.find(L'{', keypos);
            size_t obj_end = text.size();
            if (obj_start != std::wstring::npos) {
                int depth = 0;
                for (size_t i = obj_start; i < text.size(); i++) {
                    if (text[i] == L'{') depth++;
                    else if (text[i] == L'}') { if (--depth == 0) { obj_end = i; break; } }
                }
            }
            size_t sp = text.find(L"\"source\"", keypos);
            if (sp != std::wstring::npos && sp < obj_end) {
                size_t q1 = text.find(L'"', text.find(L':', sp));
                size_t q2 = text.find(L'"', q1 + 1);
                if (q1 != std::wstring::npos && q2 != std::wstring::npos)
                    m.source = text.substr(q1 + 1, q2 - q1 - 1);
            }
            auto seq = std::make_unique<Sequence>();
            seq->meta = m;
            std::wstring png_name = (m.source.empty() ? name : m.source) + L".png";
            seq->atlas_path = assets_dir_ + L"\\" + png_name;
            // 资源名直接对应 manifest 中的条目（例如 "twerk.png" -> "twerk_png"）。
            // 旧代码加 "file_" 前缀导致 LoadEmbeddedFile 永远匹配不到 kAssets，
            // 内嵌 blob 从没被真正读取，全靠磁盘 output_transparent 兜底，
            // 单独拷 exe 出去就会没素材/透明/看不到狗。
            seq->res_name = png_name;
            // 资源名里不能有点号，替换为下划线
            std::replace(seq->res_name.begin(), seq->res_name.end(), L'.', L'_');
            seq->mirror = m.flip && !m.source.empty();
            seq->resident = IsResident(name) || !m.source.empty(); // 与v41一致: source动作常驻
            // 帧缓存共享：walk_right 直接引用 walk_left 的帧，绘制时水平镜像，
            // 不再为 walk_right 单独解码/保留 239 帧（省 ~8MB 常驻内存）。
            if (!m.source.empty()) {
                seq->src_key = m.source;
                seq->mirror_draw = true;
                seq->load_state.store(Sequence::LS::READY, std::memory_order_release);
                seq->loaded.store(false, std::memory_order_release); // frames 恒空，帧从 src 取
            }
            seq->frame_w = m.cell_size.cx;
            seq->frame_h = m.cell_size.cy;
            ApplyStoreScale(*seq, TargetStoreScale());   // 按当前 zoom 预置存储尺度（默认 1.0×→0.5）
            sequences_[name] = std::move(seq);
        }
    }

    // 按指定尺度写入 store 尺寸（store = 上屏 1:1 像素基准）
    static void ApplyStoreScale(Sequence& s, double scale) {
        s.store_scale = scale;
        s.store_w = std::max(1, (int)(s.frame_w * scale + 0.5));
        s.store_h = std::max(1, (int)(s.frame_h * scale + 0.5));
    }
    // 当前 zoom 对应的帧存储尺度 = 0.5*zoom，封顶 1.0、下限 0.5。
    // zoom=1 → 0.5（默认内存 1/4 不变）；zoom=2 及以上 → 1.0（原生 1:1）；zoom<1 → 0.5。
    double TargetStoreScale() const {
        return std::max(0.5, std::min(1.0, 0.5 * zoom_));
    }

    // ---------- 帧缓存共享（walk_left/right 共用一份）与异步解码 ----------
    Sequence* SrcSeq(Sequence* s) {
        if (!s || s->src_key.empty()) return s;
        auto it = sequences_.find(s->src_key);
        return (it != sequences_.end()) ? it->second.get() : nullptr;
    }
    int FrameCount(Sequence* s) {
        Sequence* r = SrcSeq(s);
        return r ? (int)r->frames.size() : 0;
    }
    int ReadyCount(Sequence* s) {
        Sequence* r = SrcSeq(s);
        return r ? r->ready_frames.load(std::memory_order_acquire) : 0;
    }

    // 从图集提取单帧为 store 位图，目标尺寸 w*h（在后台解码线程内调用）
    static Gdiplus::Bitmap* DecodeOneFrame(Sequence& s, Gdiplus::Bitmap* atlas, int i,
                                           int w, int h) {
        int cx = (i % s.meta.atlas_cols) * s.frame_w;
        int cy = (i / s.meta.atlas_cols) * s.frame_h;
        auto fr = std::make_unique<Gdiplus::Bitmap>(w, h, PixelFormat32bppARGB);
        Gdiplus::Graphics g(fr.get());
        if (g.GetLastStatus() != Gdiplus::Ok) return nullptr;
        // 存储下采样用 Bicubic：比 Bilinear 锐约 58%（默认档清晰度核心提升点），
        // 仍远快于 Lanczos，整段 121~300 帧解码开销可接受。
        g.SetInterpolationMode(Gdiplus::InterpolationModeHighQualityBicubic);
        g.SetPixelOffsetMode(Gdiplus::PixelOffsetModeHighQuality);
        Gdiplus::RectF dst(0, 0, (Gdiplus::REAL)w, (Gdiplus::REAL)h);
        if (!s.mirror) {
            g.DrawImage(atlas, dst, (Gdiplus::REAL)cx, (Gdiplus::REAL)cy,
                        (Gdiplus::REAL)s.frame_w, (Gdiplus::REAL)s.frame_h,
                        Gdiplus::UnitPixel);
        } else {
            // 镜像提取（防御保留；当前 src_key 共享走绘制时镜像，不走到这里）
            std::unique_ptr<Gdiplus::Bitmap> tmp(
                new Gdiplus::Bitmap(w, h, PixelFormat32bppARGB));
            {
                Gdiplus::Graphics tg(tmp.get());
                tg.SetInterpolationMode(Gdiplus::InterpolationModeHighQualityBicubic);
                tg.SetPixelOffsetMode(Gdiplus::PixelOffsetModeHighQuality);
                tg.DrawImage(atlas, dst, (Gdiplus::REAL)cx, (Gdiplus::REAL)cy,
                             (Gdiplus::REAL)s.frame_w, (Gdiplus::REAL)s.frame_h,
                             Gdiplus::UnitPixel);
            }
            Gdiplus::BitmapData sd{}, dd{};
            Gdiplus::Rect r0(0, 0, w, h);
            tmp->LockBits(&r0, Gdiplus::ImageLockModeRead, PixelFormat32bppARGB, &sd);
            fr->LockBits(&r0, Gdiplus::ImageLockModeWrite, PixelFormat32bppARGB, &dd);
            if (sd.Scan0 && dd.Scan0) {
                const LONG* srow = (const LONG*)sd.Scan0;
                LONG* drow = (LONG*)dd.Scan0;
                for (int y = 0; y < h; y++) {
                    const LONG* sp = srow + (size_t)y * sd.Stride / 4;
                    LONG* dp = drow + (size_t)y * dd.Stride / 4;
                    for (int x = 0; x < w; x++)
                        dp[x] = sp[w - 1 - x];
                }
            }
            tmp->UnlockBits(&sd);
            fr->UnlockBits(&dd);
        }
        return fr.release();
    }

    // 确保序列（或其 src）至少有第 0 帧可用。
    // 首帧由 UI 线程同步解「图集 + 第 0 帧」（一次性 ~20-80ms，仅首次进入该动作时），
    // 之后把剩余帧交给后台解码线程流式填充 —— 切动作立即上图，绝无阻塞卡顿。
    void EnsureLoadedAsync(const std::wstring& name) {
        auto it = sequences_.find(name);
        if (it == sequences_.end()) return;
        Sequence& s = *it->second;
        if (!s.src_key.empty()) { EnsureLoadedAsync(s.src_key); return; }
        if (s.load_state.load(std::memory_order_acquire) == Sequence::LS::FAILED) return;
        if (s.load_state.load(std::memory_order_acquire) == Sequence::LS::READY) return;
        // 首帧已解出（READY 或 LOADING 途中）：直接可用，无需等待
        if (s.ready_frames.load(std::memory_order_acquire) >= 1) return;
        // 首次进入：UI 线程同步解出第 0 帧；剩余帧交给后台续解
        s.load_state.store(Sequence::LS::LOADING, std::memory_order_release);
        s.frames.clear();
        s.frames.resize((size_t)s.meta.frames);   // 预分配（默认构造成空指针），防后台写入 resize 竞态
        // 首次进入按当前 zoom 的存储尺度解（放大档位首次进入即高清，省一次重解码）
        double ts = TargetStoreScale();
        if (std::fabs(s.store_scale - ts) > 1e-6) ApplyStoreScale(s, ts);
        if (!DecodeFirstFrame(s)) return;
        if (s.meta.frames > 1) SubmitDecode(&s, 1);        // 后台续解 1..n-1 帧
    }

    // UI 线程：同步加载图集并解出第 0 帧（GDI+ 对象不与后台共享，各自加载 Atlas）
    bool DecodeFirstFrame(Sequence& s) {
        std::unique_ptr<Gdiplus::Bitmap> atlas(
            LoadAtlasBitmap(s.res_name.c_str(), s.atlas_path));
        if (!atlas || atlas->GetLastStatus() != Gdiplus::Ok) {
            s.load_state.store(Sequence::LS::FAILED, std::memory_order_release);
            return false;
        }
        std::unique_ptr<Gdiplus::Bitmap> fr(
            DecodeOneFrame(s, atlas.get(), 0, s.store_w, s.store_h));
        if (!fr) {
            s.load_state.store(Sequence::LS::FAILED, std::memory_order_release);
            return false;
        }
        s.frames[0] = std::move(fr);
        s.ready_frames.store(1, std::memory_order_release);
        return true;
    }

    // 可播放判定：自身或 src 已非 UNLOADED/FAILED，且首帧已解出。
    // 注意 load_state 可能是 LOADING（后台仍在续帧）—— 首帧就绪即可播放。
    bool CanPlay(const std::wstring& name) {
        auto it = sequences_.find(name);
        if (it == sequences_.end()) return false;
        Sequence* r = SrcSeq(it->second.get());
        if (!r) return false;
        Sequence::LS st = r->load_state.load(std::memory_order_acquire);
        if (st == Sequence::LS::UNLOADED || st == Sequence::LS::FAILED) return false;
        return !r->frames.empty() &&
               r->ready_frames.load(std::memory_order_acquire) >= 1;
    }

    // ---- 后台解码线程：自 from 帧起续解剩余帧（首帧已由 UI 同步解出）----
    // redecode=true 时按 scale 全量重解码到 rframes（缩放感知），完成后由 UI 换入。
    struct DecodeJob { Sequence* s = nullptr; int from = 1; bool redecode = false; double scale = 0.5; };

    void SubmitDecode(Sequence* s, int from) {
        {
            std::lock_guard<std::mutex> lk(job_mtx_);
            jobs_.push(DecodeJob{s, from, false, 0.0});
        }
        job_cv_.notify_one();
    }
    void SubmitRedecode(Sequence* s, double scale) {
        s->redecode_req.store(true, std::memory_order_release);
        {
            std::lock_guard<std::mutex> lk(job_mtx_);
            jobs_.push(DecodeJob{s, 0, true, scale});
        }
        job_cv_.notify_one();
    }

    void DecodeLoop() {
        while (true) {
            DecodeJob job;
            {
                std::unique_lock<std::mutex> lk(job_mtx_);
                job_cv_.wait(lk, [this] { return quit_ || !jobs_.empty(); });
                if (quit_ && jobs_.empty()) break;
                job = jobs_.front(); jobs_.pop();
            }
            Sequence* s = job.s;
            if (!s || s->res_name.empty()) continue;
            std::unique_ptr<Gdiplus::Bitmap> atlas(
                LoadAtlasBitmap(s->res_name.c_str(), s->atlas_path));
            if (!atlas || atlas->GetLastStatus() != Gdiplus::Ok) {
                // 后台图集加载失败（不应发生）。若首帧尚未由 UI 解出才标记失败。
                if (s->ready_frames.load(std::memory_order_acquire) < 1)
                    s->load_state.store(Sequence::LS::FAILED, std::memory_order_release);
                continue;
            }
            if (job.redecode) {
                // ---- 缩放感知重解码：全量帧按 job.scale 解到 rframes（UI 在 done 后换入）。----
                // 快照目标尺寸（此值不会被后续 SetZoom 改动，避免在途缩放被覆盖）。
                int w = std::max(1, (int)(s->frame_w * job.scale + 0.5));
                int h = std::max(1, (int)(s->frame_h * job.scale + 0.5));
                int n = s->meta.frames;
                s->rframes.clear();
                s->rframes.resize((size_t)n);
                for (int i = 0; i < n; i++) {
                    s->rframes[i] = std::unique_ptr<Gdiplus::Bitmap>(
                        DecodeOneFrame(*s, atlas.get(), i, w, h));
                }
                s->redecode_done.store(true, std::memory_order_release);
                continue;   // 注意：redecode_req 由 UI 在消费(swap)后清零
            }
            int n = s->meta.frames;
            int from = (job.from < 1) ? 0 : job.from;   // from>=1 仅补剩余帧
            // 已有重解码在途（req 置位，含 done 尚未被 UI 消费阶段）：跳过本 job 的写入，
            // 避免先用旧尺度回填 frames、或与 UI 换入动作交错产生"新旧混合分辨率"撕裂。
            // 重解码完成后 UI 会清零 req，后续正常填充按当时（新）store_w/h 解码，结果一致。
            if (s->redecode_req.load(std::memory_order_acquire)) {
                s->loaded.store(true, std::memory_order_release);
                continue;
            }
            for (int i = from; i < n; i++) {
                if (s->load_state.load(std::memory_order_acquire) == Sequence::LS::FAILED)
                    break;                              // 已失败序列不再继续填充
                std::unique_ptr<Gdiplus::Bitmap> fr(
                    DecodeOneFrame(*s, atlas.get(), i, s->store_w, s->store_h));
                if (fr) s->frames[i] = std::move(fr);
                s->ready_frames.store(i + 1, std::memory_order_release);
            }
            if (s->load_state.load(std::memory_order_acquire) != Sequence::LS::FAILED &&
                s->ready_frames.load(std::memory_order_acquire) >= 1) {
                s->loaded.store(true, std::memory_order_release);
                s->load_state.store(Sequence::LS::READY, std::memory_order_release);
            }
        }
    }

    // ---- 缩放感知：对已解码序列，按当前 zoom 的目标尺度发起重解码（若尺度有变）----
    void RequestRedecodeForScale() {
        for (auto& kv : sequences_) {
            Sequence& c = *kv.second;
            if (!c.src_key.empty()) continue;            // 镜像共享序列跟随 src，无需单独解
            if (c.frames.empty()) continue;              // 未解码：EnsureLoadedAsync 会按当前尺度解
            double ts = TargetStoreScale();
            if (std::fabs(c.store_scale - ts) < 1e-6) continue;   // 当前尺度已匹配
            if (c.redecode_req.load(std::memory_order_acquire) ||
                c.redecode_done.load(std::memory_order_acquire))
                continue;                                // 已有在途重解码，等下轮收敛
            SubmitRedecode(&c, ts);
        }
    }
    // UI 线程：消费已完成的重解码结果（换入新尺度帧）。无锁、只在 UI 线程调用。
    // 后台线程此时只写 rframes、不碰 frames（见 DecodeLoop 的 req 跳过），故换入安全。
    void SyncRedecodeSwap() {
        for (auto& kv : sequences_) {
            Sequence* r = SrcSeq(kv.second.get());
            if (!r) continue;
            if (!r->redecode_done.load(std::memory_order_acquire)) continue;
            r->frames.swap(r->rframes);
            if (!r->frames.empty() && r->frames[0]) {
                r->store_w = (int)r->frames[0]->GetWidth();
                r->store_h = (int)r->frames[0]->GetHeight();
                r->store_scale = r->frame_w ? (double)r->store_w / r->frame_w : 0.5;
            }
            r->rframes.clear();
            r->rframes.shrink_to_fit();                  // 释放旧尺度帧缓冲（新帧已换入）
            r->ready_frames.store((int)r->frames.size(), std::memory_order_release);
            r->loaded.store(true, std::memory_order_release);
            r->redecode_done.store(false, std::memory_order_release);
            r->redecode_req.store(false, std::memory_order_release);
            // 若目标尺度仍在变化（快速连点缩放），立即再申请一轮，收敛到最终尺度
            double ts = TargetStoreScale();
            if (std::fabs(r->store_scale - ts) > 1e-6)
                SubmitRedecode(r, ts);
        }
    }

    void Release(const std::wstring& name) {
        auto it = sequences_.find(name);
        if (it == sequences_.end()) return;
        Sequence& s = *it->second;
        if (s.resident || IsResident(name)) return;
        // 只在 READY 状态回收（后台解码中不能清帧；未全量解完也不算完成）
        if (s.load_state.load(std::memory_order_acquire) != Sequence::LS::READY) return;
        if (!s.src_key.empty()) return;   // 帧共享序列自身无缓存，无需清理
        s.frames.clear();
        s.frames.shrink_to_fit();
        s.rframes.clear();
        s.rframes.shrink_to_fit();
        s.redecode_done.store(false, std::memory_order_release);
        s.redecode_req.store(false, std::memory_order_release);
        s.loaded.store(false, std::memory_order_release);
        s.load_state.store(Sequence::LS::UNLOADED, std::memory_order_release);
        s.ready_frames.store(0, std::memory_order_release);
    }

    // 延迟释放：告别「动作一切换/一播完就立即清空帧」的老逻辑（那是切换卡顿的主因：
    // happy→idle→slash 每次进出都要重新解码 121~300 帧）。改为只清理「最近 12 秒
    // 无人播放」的非常驻序列，切换期间保留旧帧以避免重复解码，长期不用再回收内存。
    static const LONGLONG kReleaseAfterMs = 12000;
    void GcStale() {
        LONGLONG now = GetTickCount64();
        for (auto& kv : sequences_) {
            if (kv.second->resident || IsResident(kv.first)) continue;
            if (!kv.second->loaded.load(std::memory_order_acquire) ||
                kv.second->frames.empty()) continue;
            if (kv.first == current_key_) continue;
            if (now - kv.second->last_use > kReleaseAfterMs)
                Release(kv.first);
        }
    }

    // ---------- 播放控制 ----------
    void SetAction(const std::wstring& key, bool loop = true,
                   std::function<void()> on_finish = nullptr, int loop_start = 0) {
        auto it = sequences_.find(key);
        if (it == sequences_.end()) {
            if (on_finish) on_finish();
            return;
        }
        EnsureLoadedAsync(key);
        // 防御：加载失败或首帧未就绪时不得启动 TIMER_FRAME，否则 AdvanceFrame 空转、
        // 窗口永远不再重绘 → 画面定死在上一帧。此时回退到 idle。
        if (!CanPlay(key)) {
            if (on_finish) on_finish();
            GoIdle();
            return;
        }
        current_key_ = key;
        cur_seq_ = it->second.get();
        it->second->last_use = GetTickCount64();
        // 不再立即 Release(prev)：切换动作时保留旧帧，交给 GcStale 延迟回收，
        // 避免每个状态(如 happy→idle→slash)都要重新解码整条序列导致卡顿。
        loop_ = loop;
        loop_start_ = loop_start;
        on_finish_ = std::move(on_finish);
        frame_index_ = 0;
        double fps = cur_seq_->meta.fps > 0 ? cur_seq_->meta.fps : 24;
        SetTimer(hwnd_, TIMER_FRAME, (UINT)std::max(1.0, 1000.0/(fps*speed_)), nullptr);
        InvalidateRect(hwnd_, nullptr, FALSE);
    }

    void AdvanceFrame() {
        // 消费已完成的重解码结果（缩放切换时换入高清帧），保证画面即时变清晰
        SyncRedecodeSwap();
        if (!cur_seq_) return;
        int ready = ReadyCount(cur_seq_);
        int n = FrameCount(cur_seq_);
        if (n <= 0 || ready <= 0) return;                 // 尚无帧（首帧未就绪）
        // 下一帧还没解码出来：保持当前帧等待后台解码（解码很快，通常 1~2 拍内追平）
        if (frame_index_ + 1 >= ready && ready < n) {
            InvalidateRect(hwnd_, nullptr, FALSE);        // 继续重绘当前帧，防止画面停更
            return;
        }
        frame_index_++;
        if (frame_index_ >= n) {
            if (loop_) {
                int ls = (loop_start_ > 0 && loop_start_ < n) ? loop_start_ : 0;
                frame_index_ = ls;
            } else {
                auto cb = on_finish_;
                on_finish_ = nullptr;
                std::wstring done = current_key_;
                current_key_.clear();
                cur_seq_ = nullptr;
                if (cb) cb(); else GoIdle();
                // 关键修复：回调（如 PlayDrowsy 重入同一动作、EnterSleep 切到 sleep）
                // 可能已重新激活任意序列。若其后 current_key_ 仍等于 done（即回调
                // 重入了同一动作），此时绝不能 Release，否则刚重启的序列 frames 被
                // 清空，AdvanceFrame 永久空转 → 犯困/睡觉画面冻结。
                if (!done.empty() && done != current_key_ && !IsResident(done))
                    Release(done);
                return;
            }
        }
        InvalidateRect(hwnd_, nullptr, FALSE);
    }

    // ---------- 待机/犯困/睡觉 ----------
    std::wstring PickIdle() {
        // idle:idle_breath = 4:1
        std::vector<std::wstring> cands;
        if (sequences_.count(L"idle"))        for (int i=0;i<4;i++) cands.push_back(L"idle");
        if (sequences_.count(L"idle_breath")) cands.push_back(L"idle_breath");
        return cands.empty() ? L"" : RandChoice(cands);
    }
    void GoIdle() {
        state_ = State::Idle;
        busy_ = false;
        speed_ = 1.0;
        std::wstring k = PickIdle();
        if (!k.empty()) SetAction(k, true);
        ResetIdleTimer();
    }
    void ResetIdleTimer() {
        KillTimer(hwnd_, TIMER_IDLE);
        KillTimer(hwnd_, TIMER_RANDOM);   // 取消挂起的随机动作
        SetTimer(hwnd_, TIMER_IDLE, IDLE_TIMEOUT, nullptr);
    }
    void OnIdleTimeout() {
        if (state_ != State::Idle) return;
        KillTimer(hwnd_, TIMER_IDLE);
        state_ = State::Drowsy;
        PlayDrowsy(2);
    }
    void PlayDrowsy(int times) {
        if (!sequences_.count(L"drowsy") || times <= 0) { EnterSleep(); return; }
        SetAction(L"drowsy", false, [this,times]{ PlayDrowsy(times-1); });
    }
    void EnterSleep() {
        state_ = State::Sleeping;
        auto it = sequences_.find(L"sleep");
        int n = (it != sequences_.end()) ? (int)it->second->meta.frames : 0;
        int start = n ? (int)(n * 0.4) : 0;
        SetAction(L"sleep", true, nullptr, start);
    }
    void WakeFromSleep() {
        GoIdle();
        ScheduleRandomAction();
    }
    void ScheduleRandomAction() {
        if (!sequences_.count(L"random_action")) return;
        KillTimer(hwnd_, TIMER_RANDOM);
        SetTimer(hwnd_, TIMER_RANDOM, (UINT)RandInt(2000, 6000), nullptr);
    }
    void PlayRandomAction() {
        if (state_ != State::Idle) return;
        state_ = State::Random;
        SetAction(L"random_action", false, [this]{ GoIdle(); });
    }

    // ---------- 鼠标交互 ----------
    void OnLDown(POINT gp) {
        if (patrol_)  { SetPatrol(false);  return; }
        if (frantic_) { SetFrantic(false); return; }
        ResetIdleTimer();
        // 注意：这里必须统一用屏幕坐标（与 OnMouseMove 的 GetCursorPos 一致），
        // 旧版混用客户区坐标导致点击后窗口跳位
        pressing_ = true; moved_ = false; long_pressed_ = false;
        press_pos_ = gp;
        RECT r; GetWindowRect(hwnd_, &r);
        drag_off_x_ = r.left - gp.x;
        drag_off_y_ = r.top  - gp.y;
        drag_dir_.clear();
        suppress_release_ = false;
        SetCapture(hwnd_);   // 拖拽出窗口也持续接收鼠标事件（对应 Qt 的隐式抓取）
        SetTimer(hwnd_, TIMER_LONGPRESS, LONG_PRESS, nullptr);
    }
    void OnMouseMove(POINT gp) {
        if (!pressing_) return;
        ResetIdleTimer();
        if (!moved_) {
            if (abs(gp.x-press_pos_.x)+abs(gp.y-press_pos_.y) > DRAG_THRESHOLD) {
                moved_ = true;
                KillTimer(hwnd_, TIMER_LONGPRESS);
                KillTimer(hwnd_, TIMER_CLICK);
                state_ = State::Drag;
            }
        }
        if (moved_) {
            MoveWindow(hwnd_, gp.x+drag_off_x_, gp.y+drag_off_y_,
                       WndW(), WndH(), TRUE);
            int dx = gp.x - press_pos_.x;
            if (dx < -DRAG_THRESHOLD)       SetDragDir(L"walk_left");
            else if (dx > DRAG_THRESHOLD)   SetDragDir(L"walk_right");
        }
    }
    void SetDragDir(const std::wstring& d) {
        if (drag_dir_ == d) return;
        drag_dir_ = d;
        SetAction(d, true);
    }
    void OnLUp(POINT) {
        KillTimer(hwnd_, TIMER_LONGPRESS);
        if (pressing_) ReleaseCapture();   // 释放 OnLDown 里的 SetCapture
        pressing_ = false;
        if (suppress_release_) { suppress_release_ = false; return; }
        if (moved_)    { moved_=false; drag_dir_.clear(); GoIdle(); return; }
        if (long_pressed_) { long_pressed_=false; GoIdle(); return; }
        if (state_ == State::Sleeping) { WakeFromSleep(); return; }
        SetTimer(hwnd_, TIMER_CLICK, CLICK_DELAY, nullptr);
    }
    void OnDblClick(POINT) {
        ResetIdleTimer();
        KillTimer(hwnd_, TIMER_CLICK);
        KillTimer(hwnd_, TIMER_LONGPRESS);
        pressing_ = false; moved_ = false;
        ReleaseCapture();          // 双击时 LUp 已释放，这里兜底
        suppress_release_ = true;
        if (state_ == State::Sleeping) { WakeFromSleep(); return; }
        if (patrol_)  SetPatrol(false);
        if (frantic_) SetFrantic(false);
        if (sequences_.count(L"twerk"))
            SetAction(L"twerk", false, [this]{ GoIdle(); });
        else
            SetPatrol(!patrol_);
    }
    void OnLongPress() {
        if (!pressing_ || moved_) return;
        long_pressed_ = true;
        state_ = State::Happy;
        // happy/happy2 随机
        std::vector<std::wstring> cands;
        if (sequences_.count(L"happy"))  cands.push_back(L"happy");
        if (sequences_.count(L"happy2")) cands.push_back(L"happy2");
        SetAction(cands.empty() ? L"happy" : RandChoice(cands), true);
    }
    void OnSingleClick() {
        // slash2:slash:click_action = 4:1:1
        std::vector<std::wstring> cands;
        if (sequences_.count(L"slash2"))       for (int i=0;i<4;i++) cands.push_back(L"slash2");
        if (sequences_.count(L"slash"))        cands.push_back(L"slash");
        if (sequences_.count(L"click_action")) cands.push_back(L"click_action");
        if (cands.empty()) { GoIdle(); return; }
        SetAction(RandChoice(cands), false, [this]{ GoIdle(); });
    }

    // ---------- 缩放 ----------
    void SetZoom(double z) {
        z = std::min(3.0, std::max(0.3, z));
        RECT r; GetWindowRect(hwnd_, &r);
        int cx = (r.left+r.right)/2, cy = (r.top+r.bottom)/2;
        zoom_ = z;
        int w = WndW(), h = WndH();
        MoveWindow(hwnd_, cx-w/2, cy-h/2, w, h, TRUE);
        // 先消费上一轮已完成的重解码，再按新尺度发起重解码（放大档自动切换为高清帧）
        SyncRedecodeSwap();
        RequestRedecodeForScale();
        InvalidateRect(hwnd_, nullptr, FALSE);
    }
    int WndW() const { return (int)(WIDTH * zoom_); }
    int WndH() const { return (int)(WND_H_BASE  * zoom_); }

    // ---------- 巡逻/乱跑 ----------
    void PickPatrolDir(const wchar_t* avoid) {
        std::vector<std::wstring> dirs{L"left",L"right",L"up",L"down"};
        if (avoid) {
            std::wstring a = avoid;
            dirs.erase(std::remove_if(dirs.begin(), dirs.end(),
                       [&](const std::wstring& d){return d==a;}), dirs.end());
        }
        patrol_dir_ = RandChoice(dirs);
        // 上/下也复用侧向走路动画
        SetAction(patrol_dir_==L"left"||patrol_dir_==L"up" ? L"walk_left" : L"walk_right", true);
    }
    void SetPatrol(bool on) {
        on = !!on;
        if (on == patrol_) return;
        patrol_ = on;
        if (patrol_) {
            if (frantic_) SetFrantic(false);
            busy_ = false;
            state_ = State::Patrol;
            speed_ = 1.0;
            patrol_ticks_ = 0;
            patrol_next_turn_ = RandInt(50, 100);
            PickPatrolDir(nullptr);
            SetTimer(hwnd_, TIMER_PATROL, 50, nullptr);
        } else {
            KillTimer(hwnd_, TIMER_PATROL);
            GoIdle();
        }
    }
    void SetFrantic(bool on) {
        on = !!on;
        if (on == frantic_) return;
        frantic_ = on;
        if (frantic_) {
            if (patrol_) SetPatrol(false);
            busy_ = false;
            state_ = State::Patrol;
            speed_ = FRANTIC_ANIM_SPEED;
            patrol_ticks_ = 0;
            patrol_next_turn_ = RandInt(FRANTIC_TURN_MIN, FRANTIC_TURN_MAX);
            PickPatrolDir(nullptr);
            SetTimer(hwnd_, TIMER_PATROL, 50, nullptr);
        } else {
            KillTimer(hwnd_, TIMER_PATROL);
            speed_ = 1.0;
            GoIdle();
        }
    }
    void OnPatrolTick() {
        HMONITOR mon = MonitorFromPoint(CenterPt(), MONITOR_DEFAULTTONEAREST);
        RECT work{};
        mi_.cbSize = sizeof(MONITORINFO);   // 修复：cbSize 必须初始化，否则 GetMonitorInfoW 返回失败 → 巡逻/乱跑无法移动
        if (!mon || !GetMonitorInfoW(mon, &mi_) ) { SetPatrol(false); return; }
        work = mi_.rcWork;
        RECT r; GetWindowRect(hwnd_, &r);
        int x = r.left, y = r.top;
        int step = (int)(4 * (frantic_ ? FRANTIC_MOVE_SPEED : 1.0));
        int nx=x, ny=y;
        if      (patrol_dir_==L"left")  nx -= step;
        else if (patrol_dir_==L"right") nx += step;
        else if (patrol_dir_==L"up")    ny -= step;
        else                            ny += step;
        int w = r.right-r.left, h = r.bottom-r.top;
        if (nx <= work.left)              { nx = work.left;             PickPatrolDir(L"left"); }
        else if (nx >= work.right - w)    { nx = work.right - w;        PickPatrolDir(L"right"); }
        if (ny <= work.top)               { ny = work.top;              PickPatrolDir(L"up"); }
        else if (ny >= work.bottom - h)   { ny = work.bottom - h;       PickPatrolDir(L"down"); }
        patrol_ticks_++;
        if (patrol_ticks_ >= patrol_next_turn_) {
            patrol_ticks_ = 0;
            if (frantic_) patrol_next_turn_ = RandInt(FRANTIC_TURN_MIN, FRANTIC_TURN_MAX);
            else          patrol_next_turn_ = RandInt(50, 100);
            PickPatrolDir(nullptr);
        }
        MoveWindow(hwnd_, nx, ny, w, h, TRUE);
    }
    POINT CenterPt() {
        RECT r; GetWindowRect(hwnd_, &r);
        return { (r.left+r.right)/2, (r.top+r.bottom)/2 };
    }

    // ---------- 电源 ----------
    void PowerAction(const wchar_t* mode) {
        bool is_shutdown = wcscmp(mode, L"shutdown")==0;
        std::wstring title = is_shutdown ? L"关机" : L"重启";
        std::wstring msg = L"确定要" + title + L"吗？";
        if (MessageBoxW(hwnd_, msg.c_str(), title.c_str(),
                        MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2) == IDYES) {
            std::wstring cmd = is_shutdown ? L"shutdown /s /t 1" : L"shutdown /r /t 1";
            _wsystem(cmd.c_str());
        } else {
            GoIdle();
        }
    }

    // ---------- 右键菜单 ----------
    void ShowContextMenu(POINT gp) {
        ResetIdleTimer();
        HMENU menu = CreatePopupMenu();
        HMENU sw = CreatePopupMenu();

        struct { const wchar_t* key; const wchar_t* label; } items[] = {
            {L"idle", L"待机"}, {L"idle_breath", L"待机（呼吸）"},
            {L"happy", L"开心"}, {L"happy2", L"开心（二）"},
            {L"sleep", L"睡觉"}, {L"drowsy", L"犯困"},
            {L"random_action", L"随机动作"},
            {L"slash", L"劈砍"}, {L"slash2", L"劈砍（二）"},
            {L"walk_left", L"向左走"}, {L"walk_right", L"向右走"},
            {L"click_action", L"单击动作"}, {L"twerk", L"扭屁股"} };
        int id = CMD_SWITCH_BASE;
        for (auto& it : items) {
            if (!sequences_.count(it.key)) continue;
            AppendMenuW(sw, MF_STRING, id++, it.label);
        }

        AppendMenuW(menu, MF_STRING, CMD_SHUTDOWN, L"关机");
        AppendMenuW(menu, MF_STRING, CMD_RESTART,  L"重启");
        AppendMenuW(menu, MF_POPUP,  (UINT_PTR)sw, L"切换动作");
        AppendMenuW(menu, MF_STRING| (patrol_ ?MF_CHECKED:MF_UNCHECKED),  CMD_PATROL,  L"巡逻模式");
        AppendMenuW(menu, MF_STRING| (frantic_?MF_CHECKED:MF_UNCHECKED),  CMD_FRANTIC, L"乱跑模式");
        AppendMenuW(menu, MF_SEPARATOR, 0, nullptr);
        AppendMenuW(menu, MF_STRING, CMD_ZOOM_IN,   L"放大");
        AppendMenuW(menu, MF_STRING, CMD_ZOOM_OUT,  L"缩小");
        AppendMenuW(menu, MF_STRING, CMD_ZOOM_RESET,L"默认大小(100%)");
        AppendMenuW(menu, MF_SEPARATOR, 0, nullptr);
        AppendMenuW(menu, MF_STRING, CMD_EXIT,   L"退出（关闭桌宠）");
        AppendMenuW(menu, MF_STRING, CMD_CANCEL, L"取消");

        SetForegroundWindow(hwnd_);
        int cmd = TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON,
                                 gp.x, gp.y, 0, hwnd_, nullptr);
        DestroyMenu(menu);

        switch (cmd) {
        case CMD_SHUTDOWN: PowerAction(L"shutdown"); break;
        case CMD_RESTART:  PowerAction(L"restart");  break;
        case CMD_PATROL:   SetPatrol(!patrol_);   break;
        case CMD_FRANTIC:  SetFrantic(!frantic_); break;
        case CMD_ZOOM_IN:   SetZoom(zoom_*1.4);   break;
        case CMD_ZOOM_OUT:  SetZoom(zoom_/1.4);   break;
        case CMD_ZOOM_RESET:SetZoom(1.0);         break;
        case CMD_EXIT:      PostQuitMessage(0);    break;
        case CMD_CANCEL:    break;
        default:
            if (cmd >= CMD_SWITCH_BASE && cmd < CMD_SWITCH_BASE + 20) {
                // 找到对应动作名
                int idx = cmd - CMD_SWITCH_BASE, j=0;
                for (auto& it : items) {
                    if (!sequences_.count(it.key)) continue;
                    if (j++ == idx) { ManualSwitch(it.key); break; }
                }
            }
        }
    }
    void ManualSwitch(const std::wstring& key) {
        busy_ = false;
        KillTimer(hwnd_, TIMER_RANDOM);
        if (patrol_)  SetPatrol(false);
        if (frantic_) SetFrantic(false);
        if (key == L"sleep") EnterSleep();
        else if (key==L"idle"||key==L"idle_breath") { state_=State::Idle; SetAction(key,true); ResetIdleTimer(); }
        else if (key==L"happy"||key==L"happy2") { state_=State::Happy; SetAction(key,true); }
        else if (key==L"random_action") SetAction(key,false,[this]{GoIdle();});
        else if (key==L"drowsy") { state_=State::Drowsy; SetAction(key,false,[this]{GoIdle();}); }
        else if (key==L"slash"||key==L"slash2") SetAction(key,false,[this]{GoIdle();});
        else if (key==L"click_action") SetAction(key,false,[this]{GoIdle();});
        else if (key==L"twerk") SetAction(key,false,[this]{GoIdle();});
        else if (key==L"walk_left"||key==L"walk_right") SetAction(key,true);
        else GoIdle();
    }

    // ---------- 绘制 ----------
    // 取当前帧位图。镜像序列（walk_right）不复制帧缓存：直接取 src 序列的帧，
    // 绘制时逐像素水平翻转到复用 scratch 位图（每帧开销 ~万分之一毫秒，可忽略）。
    Gdiplus::Bitmap* FrameAt(Sequence* s, int idx) {
        Sequence* r = SrcSeq(s);
        if (!r || idx < 0 || idx >= (int)r->frames.size()) return nullptr;
        Gdiplus::Bitmap* base = r->frames[idx].get();
        if (!base) return nullptr;
        if (!s->mirror_draw) return base;
        if (!mirror_scratch_ || mirror_scratch_->GetWidth() != (UINT)r->store_w ||
            mirror_scratch_->GetHeight() != (UINT)r->store_h) {
            mirror_scratch_.reset(new Gdiplus::Bitmap(r->store_w, r->store_h,
                                                      PixelFormat32bppARGB));
        }
        if (!mirror_scratch_) return base;
        Gdiplus::BitmapData sd{}, dd{};
        Gdiplus::Rect r0(0, 0, r->store_w, r->store_h);
        base->LockBits(&r0, Gdiplus::ImageLockModeRead, PixelFormat32bppARGB, &sd);
        mirror_scratch_->LockBits(&r0, Gdiplus::ImageLockModeWrite, PixelFormat32bppARGB, &dd);
        if (sd.Scan0 && dd.Scan0) {
            const LONG* srow = (const LONG*)sd.Scan0;
            LONG* drow = (LONG*)dd.Scan0;
            for (int y = 0; y < r->store_h; y++) {
                const LONG* sp = srow + (size_t)y * sd.Stride / 4;
                LONG* dp = drow + (size_t)y * dd.Stride / 4;
                for (int x = 0; x < r->store_w; x++)
                    dp[x] = sp[r->store_w - 1 - x];
            }
        }
        base->UnlockBits(&sd);
        mirror_scratch_->UnlockBits(&dd);
        return mirror_scratch_.get();
    }

    void Paint(HDC hdc) {
        // 缩放切换后即使没有帧定时器（如静止待机），也借此机会换入高清帧
        SyncRedecodeSwap();
        RECT rc; GetClientRect(hwnd_, &rc);
        int ww = rc.right - rc.left, wh = rc.bottom - rc.top;

        HDC screen_dc = GetDC(nullptr);
        HDC mem = CreateCompatibleDC(screen_dc);
        // 关键：必须用 32bpp 位图，CreateCompatibleBitmap 对分层窗口可能给低色深导致 alpha 全 0
        BITMAPINFO bmi{};
        bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        bmi.bmiHeader.biWidth = ww;
        bmi.bmiHeader.biHeight = -wh;   // top-down
        bmi.bmiHeader.biPlanes = 1;
        bmi.bmiHeader.biBitCount = 32;
        bmi.bmiHeader.biCompression = BI_RGB;
        void* bits = nullptr;
        HBITMAP bmp = CreateDIBSection(screen_dc, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
        ReleaseDC(nullptr, screen_dc);
        if (!bmp || !bits) return;
        HBITMAP old = (HBITMAP)SelectObject(mem, bmp);

        Gdiplus::Graphics g(mem);
        g.SetSmoothingMode(Gdiplus::SmoothingModeHighQuality);
        g.SetInterpolationMode(Gdiplus::InterpolationModeHighQualityBicubic);
        g.Clear(Gdiplus::Color(0,0,0,0));   // 全透明

#ifdef PET_TEST_SOLID
        // 实验8：绕过所有素材绘制，手写全窗不透明红屏
        {
            BYTE* px = (BYTE*)bits;
            for (int i = 0; i < ww*wh; i++) { px[i*4]=40; px[i*4+1]=60; px[i*4+2]=230; px[i*4+3]=255; }
        }
#else
        if (cur_seq_ && frame_index_ >= 0) {
            auto* fr = FrameAt(cur_seq_, frame_index_);
            if (fr) {
                double sx = (double)ww / ORIG_FRAME_W;
                double sy = (double)wh / ORIG_FRAME_H;
                int dx = (int)(cur_seq_->meta.crop_offset.x * sx);
                int dy = (int)(cur_seq_->meta.crop_offset.y * sy);
                int dw = (int)(cur_seq_->frame_w * sx);
                int dh = (int)(cur_seq_->frame_h * sy);
                Gdiplus::Rect dst(dx, dy, dw, dh);
                g.DrawImage(fr, dst, 0, 0,
                            cur_seq_->store_w, cur_seq_->store_h,
                            Gdiplus::UnitPixel);
            }
        }
#endif
        g.Flush();

        // UpdateLayeredWindow: 整窗 alpha 按像素
        POINT src{0,0};
        BLENDFUNCTION bf{AC_SRC_OVER, 0, 255, AC_SRC_ALPHA};
        SIZE sz{ww, wh};
        HDC screen = GetDC(nullptr);
        UpdateLayeredWindow(hwnd_, screen, nullptr, &sz, mem, &src, 0, &bf, ULW_ALPHA);
        ReleaseDC(nullptr, screen);

        SelectObject(mem, old);
        DeleteObject(bmp);
        DeleteDC(mem);
    }

    // ---------- 窗口创建 ----------
    void CreateWnd() {
        WNDCLASSEXW wc{sizeof(wc)};
        wc.style         = CS_DBLCLKS;   // 必需：否则系统不发送 WM_LBUTTONDBLCLK，双击扭屁股失效
        wc.lpfnWndProc   = WndProc;
        wc.hInstance     = GetModuleHandleW(nullptr);
        wc.lpszClassName = L"DaodunPetCpp";
        wc.hCursor       = LoadCursorW(nullptr, IDC_ARROW);
        // exe 内嵌的刀盾狗图标（icon.o 资源 1），Explorer/任务切换显示狗图标而非默认图标
        wc.hIcon         = (HICON)LoadIconW(wc.hInstance, MAKEINTRESOURCEW(1));
        wc.hIconSm       = wc.hIcon;
        RegisterClassExW(&wc);

        hwnd_ = CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            wc.lpszClassName, L"", WS_POPUP,
            300, 300, WndW(), WndH(),
            nullptr, nullptr, wc.hInstance, this);
        // 运行时窗口图标（Alt+Tab / 任务视图显示狗图标）
        if (wc.hIcon) {
            SendMessageW(hwnd_, WM_SETICON, ICON_BIG,   (LPARAM)wc.hIcon);
            SendMessageW(hwnd_, WM_SETICON, ICON_SMALL, (LPARAM)wc.hIcon);
        }
        ShowWindow(hwnd_, SW_SHOWNOACTIVATE);
    }

    static LRESULT CALLBACK WndProc(HWND h, UINT msg, WPARAM wp, LPARAM lp) {
        PetWindow* self = nullptr;
        if (msg == WM_NCCREATE) {
            self = (PetWindow*)((CREATESTRUCTW*)lp)->lpCreateParams;
            SetWindowLongPtrW(h, GWLP_USERDATA, (LONG_PTR)self);
        } else {
            self = (PetWindow*)GetWindowLongPtrW(h, GWLP_USERDATA);
        }
        if (!self) return DefWindowProcW(h, msg, wp, lp);
        return self->HandleMsg(h, msg, wp, lp);
    }

    LRESULT HandleMsg(HWND h, UINT msg, WPARAM wp, LPARAM lp) {
        switch (msg) {
        case WM_PAINT: {
            PAINTSTRUCT ps;
            HDC hdc = BeginPaint(h, &ps);
            Paint(hdc);
            EndPaint(h, &ps);
            return 0;
        }
        case WM_TIMER:
            switch ((int)wp) {
            case TIMER_FRAME:     AdvanceFrame(); break;
            case TIMER_LONGPRESS: KillTimer(h,TIMER_LONGPRESS); OnLongPress(); break;
            case TIMER_CLICK:     KillTimer(h,TIMER_CLICK); OnSingleClick(); break;
            case TIMER_IDLE:      OnIdleTimeout(); break;
            case TIMER_RANDOM:    KillTimer(h,TIMER_RANDOM); PlayRandomAction(); break;
            case TIMER_PATROL:    OnPatrolTick(); break;
            case TIMER_GC:        GcStale(); break;
            }
            return 0;
        case WM_LBUTTONDOWN:
            // 必须传屏幕坐标（AbsPt）！旧版传 lp 客户区坐标，导致 drag_off_ 按
            // 客户区算、OnMouseMove 却按屏幕坐标应用 → 点击时手稍微一抖（>5px）
            // 窗口就按错误偏移瞬间跳位（实测: 8px 抖动 -> 300px 乱窜）。
            OnLDown(AbsPt()); return 0;
        case WM_MOUSEMOVE:    if (pressing_) OnMouseMove(AbsPt()); return 0;
        case WM_LBUTTONUP:    OnLUp(AbsPt()); return 0;
        case WM_LBUTTONDBLCLK:OnDblClick(AbsPt()); return 0;
        case WM_RBUTTONUP: {
            POINT gp = AbsPt();
            ShowContextMenu(gp);
            return 0;
        }
        case WM_NCHITTEST: {
            // 按 alpha 判定：全透明处点击穿透
            return HTCLIENT;
        }
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
        }
        return DefWindowProcW(h, msg, wp, lp);
    }

    POINT AbsPt() {
        POINT p; GetCursorPos(&p);
        return p;
    }

private:
    enum class State { Idle, Drowsy, Sleeping, Happy, Drag, Patrol, Random };
    static const int CMD_SWITCH_BASE = 100;
    enum { CMD_SHUTDOWN=201, CMD_RESTART, CMD_PATROL, CMD_FRANTIC,
           CMD_ZOOM_IN, CMD_ZOOM_OUT, CMD_ZOOM_RESET, CMD_EXIT, CMD_CANCEL };

    std::wstring assets_dir_;
    double zoom_ = 1.0;
    HWND hwnd_ = nullptr;
    std::map<std::wstring, std::unique_ptr<Sequence>> sequences_;

    // ---- 后台解码线程（切卡顿根治）+ 帧共享 scratch ----
    std::thread decode_thread_;
    std::mutex job_mtx_;
    std::condition_variable job_cv_;
    bool quit_ = false;
    std::queue<DecodeJob> jobs_;
    std::unique_ptr<Gdiplus::Bitmap> mirror_scratch_;

    State state_ = State::Idle;
    std::wstring current_key_;
    Sequence* cur_seq_ = nullptr;
    int frame_index_ = 0;
    bool loop_ = true;
    int loop_start_ = 0;
    std::function<void()> on_finish_;
    bool busy_ = false;
    double speed_ = 1.0;

    bool pressing_ = false, moved_ = false, long_pressed_ = false;
    bool suppress_release_ = false;
    POINT press_pos_{};
    int drag_off_x_ = 0, drag_off_y_ = 0;
    std::wstring drag_dir_;

    bool patrol_ = false, frantic_ = false;
    std::wstring patrol_dir_ = L"left";
    int patrol_ticks_ = 0, patrol_next_turn_ = 60;
    MONITORINFO mi_{};
};

// ---------------- main ----------------
int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    // 高精度计时：把系统计时分辨率提升到 1ms（默认 ~15.6ms），
    // 让 WM_TIMER 驱动的动画帧节奏均匀（24fps → 41.67ms 节拍），
    // 消除帧间隔忽快忽慢带来的「卡顿感」。退出时 timeEndPeriod 还原。
    timeBeginPeriod(1);
    // DPI 感知：不声明的话系统会对窗口位图做 DPI 虚拟化拉伸，画面发糊
    SetProcessDPIAware();
    // 单实例：已有桌宠在跑就直接退出（防止双击两次出现两只狗）。
    // 自检(selftest)构建跳过互斥，便于在真机桌宠运行时做取证/验证。
#ifndef PET_SELFTEST
    HANDLE mutex = CreateMutexW(nullptr, TRUE, L"DaodunPetCpp_SingleInstance");
    if (mutex && GetLastError() == ERROR_ALREADY_EXISTS) {
        if (mutex) CloseHandle(mutex);
        return 0;
    }
#else
    HANDLE mutex = nullptr;
#endif
    Gdiplus::GdiplusStartupInput gsi;
    ULONG_PTR tok;
    GdiplusStartup(&tok, &gsi, nullptr);

    // 素材目录：exe 同目录 output_transparent
    std::wstring assets = ExeDir() + L"\\output_transparent";
    double zoom = 1.0;
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    for (int i = 1; argv && i < argc; i++) {
        if (!wcsncmp(argv[i], L"--zoom", 6) || !wcsncmp(argv[i], L"/zoom", 5)) {
            if (i+1 < argc) zoom = wcstod(argv[++i], nullptr);
        } else if (i+1 < argc && (wcscmp(argv[i-1],L"--assets")==0)) {
            assets = argv[i];
        }
    }
    if (argv) LocalFree(argv);

    MSG msg;
    {
        PetWindow win(assets, zoom);
        while (GetMessageW(&msg, nullptr, 0, 0) > 0) {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
    }
    Gdiplus::GdiplusShutdown(tok);
    timeEndPeriod(1);
    if (mutex) CloseHandle(mutex);
    return 0;
}
