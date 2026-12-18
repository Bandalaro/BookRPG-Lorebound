// The few wxWidgets calls wxDragon 0.9.25 does not wrap (gui-spike README "Friction" 4 and 5): the wxAUI dock art
// colours/metrics, the wxPropertyGrid cell colours, glyphs, captions. Names match gui/ui/skin.json, which
// wxPython applies through its own bindings (gui/python/lorebound_gui/skin.py), so both front ends paint the same.
#include <wx/wx.h>
#include <wx/aui/framemanager.h>
#include <wx/aui/dockart.h>
#include <wx/propgrid/propgrid.h>
#include <wx/display.h>
#include <cstring>

static wxColour rgb(unsigned v) { return wxColour((v >> 16) & 255, (v >> 8) & 255, v & 255); }

struct Id { const char* name; int id; };
static const Id AUI_COLOURS[] = {
    {"BACKGROUND", wxAUI_DOCKART_BACKGROUND_COLOUR}, {"SASH", wxAUI_DOCKART_SASH_COLOUR},
    {"ACTIVE_CAPTION", wxAUI_DOCKART_ACTIVE_CAPTION_COLOUR},
    {"ACTIVE_CAPTION_GRADIENT", wxAUI_DOCKART_ACTIVE_CAPTION_GRADIENT_COLOUR},
    {"INACTIVE_CAPTION", wxAUI_DOCKART_INACTIVE_CAPTION_COLOUR},
    {"INACTIVE_CAPTION_GRADIENT", wxAUI_DOCKART_INACTIVE_CAPTION_GRADIENT_COLOUR},
    {"ACTIVE_CAPTION_TEXT", wxAUI_DOCKART_ACTIVE_CAPTION_TEXT_COLOUR},
    {"INACTIVE_CAPTION_TEXT", wxAUI_DOCKART_INACTIVE_CAPTION_TEXT_COLOUR},
    {"BORDER", wxAUI_DOCKART_BORDER_COLOUR}, {"GRIPPER", wxAUI_DOCKART_GRIPPER_COLOUR},
};
static const Id AUI_METRICS[] = {
    {"SASH_SIZE", wxAUI_DOCKART_SASH_SIZE}, {"CAPTION_SIZE", wxAUI_DOCKART_CAPTION_SIZE},
    {"GRIPPER_SIZE", wxAUI_DOCKART_GRIPPER_SIZE}, {"PANE_BORDER_SIZE", wxAUI_DOCKART_PANE_BORDER_SIZE},
    {"PANE_BUTTON_SIZE", wxAUI_DOCKART_PANE_BUTTON_SIZE}, {"GRADIENT_TYPE", wxAUI_DOCKART_GRADIENT_TYPE},
};
static int find(const Id* t, size_t n, const char* name) {
    for (size_t i = 0; i < n; i++) if (!strcmp(t[i].name, name)) return t[i].id;
    return -1;
}

static wxAuiDockArt* art(void* frame) {
    wxAuiManager* m = wxAuiManager::GetManager(reinterpret_cast<wxWindow*>(frame));
    return m ? m->GetArtProvider() : nullptr;
}

extern "C" int lb_aui_colour(void* frame, const char* name, unsigned v) {
    wxAuiDockArt* a = art(frame);
    int id = find(AUI_COLOURS, sizeof AUI_COLOURS / sizeof *AUI_COLOURS, name);
    if (!a || id < 0) return 0;
    a->SetColour(id, rgb(v));
    return 1;
}

extern "C" int lb_aui_metric(void* frame, const char* name, int v) {
    wxAuiDockArt* a = art(frame);
    int id = find(AUI_METRICS, sizeof AUI_METRICS / sizeof *AUI_METRICS, name);
    if (!a || id < 0) return 0;
    a->SetMetric(id, v);
    return 1;
}

extern "C" int lb_pg_colour(void* grid, const char* name, unsigned v) {
    wxPropertyGrid* g = wxDynamicCast(reinterpret_cast<wxWindow*>(grid), wxPropertyGrid);
    if (!g) return 0;
    wxColour c = rgb(v);
    if (!strcmp(name, "CaptionBackground")) g->SetCaptionBackgroundColour(c);
    else if (!strcmp(name, "CaptionText")) g->SetCaptionTextColour(c);
    else if (!strcmp(name, "CellBackground")) g->SetCellBackgroundColour(c);
    else if (!strcmp(name, "CellText")) g->SetCellTextColour(c);
    else if (!strcmp(name, "CellDisabledText")) g->SetCellDisabledTextColour(c);
    else if (!strcmp(name, "EmptySpace")) g->SetEmptySpaceColour(c);
    else if (!strcmp(name, "Line")) g->SetLineColour(c);
    else if (!strcmp(name, "Margin")) g->SetMarginColour(c);
    else if (!strcmp(name, "SelectionBackground")) g->SetSelectionBackgroundColour(c);
    else if (!strcmp(name, "SelectionText")) g->SetSelectionTextColour(c);
    else return 0;
    return 1;
}

// gui/ui embedded in the exe (main.rs include_bytes!): one file into wx's memory: filesystem, so the XRC loads as
// "memory:main.xrc" and its "icons/x.png" paths resolve beside it (wxPython: wx.MemoryFSHandler.AddFile).
#include <wx/filesys.h>
#include <wx/fs_mem.h>
extern "C" int lb_memfs_add(const char* name, const void* data, size_t len) {
    static bool once = false;
    if (!once) { wxFileSystem::AddHandler(new wxMemoryFSHandler); once = true; }
    wxMemoryFSHandler::AddFile(wxString::FromUTF8(name), data, len);
    return 1;
}

// cells.rs: one TUI cell's text glyph, the SAME wx calls as gui/python/lorebound_gui/cells.glyph (24-bit bitmap,
// px pixels, centred, transparent text background) -> w*h*3 RGB bytes in out. GDI does no font fallback, so a char
// Consolas lacks comes from the first FALLBACK face that has it (cells.face), smaller when wider than its cells.
#include <wx/dcmemory.h>
#include <algorithm>
#include <map>
#include <tuple>
#ifdef __WXMSW__
#include <wx/msw/wrapwin.h>
#endif
static int floordiv(int a, int b) { return a >= 0 ? a / b : -((-a + b - 1) / b); }
static const char* FACES[] = {"Consolas", "Segoe UI Symbol", "Segoe UI Emoji", "Segoe UI"};  // cells FONT + FALLBACK
static const wxFont& font(bool bold, int face, int px) {
    static std::map<std::tuple<bool, int, int>, wxFont> fonts;
    auto k = std::make_tuple(bold, face, px);
    auto it = fonts.find(k);
    if (it == fonts.end())
        it = fonts.emplace(k, wxFont(wxFontInfo(wxSize(0, px)).Family(wxFONTFAMILY_TELETYPE).FaceName(FACES[face]).Bold(bold))).first;
    return it->second;
}
// cells.face: the FACES index that draws s (by its first char). ASCII: Consolas; past U+FFFF (a UTF-16 surrogate, which
// GetGlyphIndicesW cannot test and Consolas never has): Segoe UI Emoji; else the first face whose glyph index is not
// 0xFFFF (GGI_MARK_NONEXISTING_GLYPHS) with it selected in a MemoryDC; none: Consolas. Not MSW: Consolas, as before.
static int face(const wxString& s, int px) {
#ifdef __WXMSW__
    unsigned c = s.empty() ? 0 : (unsigned)s[0].GetValue();
    if (c < 0x80) return 0;
    if (c >= 0xD800 && c < 0xDC00) return 2;
    static std::map<unsigned, int> faces;
    auto it = faces.find(c);
    if (it != faces.end()) return it->second;
    int f = 0;
    for (int i = 0; i < 4; i++) {
        wxBitmap one(1, 1, 24);
        wxMemoryDC dc(one);
        dc.SetFont(font(false, i, px));
        wchar_t ch = (wchar_t)c;
        WORD idx = 0;
        bool has = GetGlyphIndicesW((HDC)dc.GetHDC(), &ch, 1, &idx, GGI_MARK_NONEXISTING_GLYPHS) == 1 && idx != 0xFFFF;
        dc.SelectObject(wxNullBitmap);
        if (has) { f = i; break; }
    }
    return faces[c] = f;
#else
    return 0;
#endif
}
extern "C" int lb_glyph(const char* utf8, int bold, int w, int h, int px, unsigned fg, unsigned bg, unsigned char* out) {
    wxString s = wxString::FromUTF8(utf8);
    int f = face(s, px);
    wxBitmap bmp(w, h, 24);
    wxMemoryDC dc(bmp);
    dc.SetBackground(wxBrush(rgb(bg)));
    dc.Clear();
    dc.SetFont(font(bold != 0, f, px));
    dc.SetTextForeground(rgb(fg));
    dc.SetBackgroundMode(wxTRANSPARENT);
    wxCoord tw = 0, th = 0;
    dc.GetTextExtent(s, &tw, &th);
    if (f && tw > w) {   // a fallback glyph wider than its cells: smaller, never cut (as a terminal fits it)
        dc.SetFont(font(bold != 0, f, std::max(8, px * w / tw)));
        dc.GetTextExtent(s, &tw, &th);
    }
    dc.DrawText(s, floordiv(w - tw, 2), floordiv(h - th, 2));
    dc.SelectObject(wxNullBitmap);
    wxImage img = bmp.ConvertToImage();
    std::memcpy(out, img.GetData(), (size_t)w * h * 3);
    return 1;
}

// tuiview.rs: the hosted TUI pane's caption follows its screen; the pane takes tab / arrows / enter itself
// (wxPython: AuiPaneInfo.Caption + wx.WANTS_CHARS).
extern "C" int lb_aui_caption(void* frame, const char* name, const char* caption) {
    wxAuiManager* m = wxAuiManager::GetManager(reinterpret_cast<wxWindow*>(frame));
    if (!m) return 0;
    wxAuiPaneInfo& p = m->GetPane(wxString::FromUTF8(name));
    if (!p.IsOk()) return 0;
    p.Caption(wxString::FromUTF8(caption));
    m->Update();
    return 1;
}
extern "C" int lb_wants_chars(void* win) {
    wxWindow* w = reinterpret_cast<wxWindow*>(win);
    w->SetWindowStyleFlag(w->GetWindowStyleFlag() | wxWANTS_CHARS);
    return 1;
}
// script.rs: the test window shows without being activated, so the owner keeps the keyboard (wxPython
// Frame.ShowWithoutActivating in gui/python/lorebound_gui/script.py).
extern "C" int lb_show_na(void* frame) {
    wxTopLevelWindow* w = wxDynamicCast(reinterpret_cast<wxWindow*>(frame), wxTopLevelWindow);
    if (!w) return 0;
    w->ShowWithoutActivating();
    return 1;
}

// The app icon on a frame's title bar and taskbar button: group icon 1 of this exe (ui/app.rc embeds
// assets/icons/app-icon.ico with all its sizes, so each place picks its own). A null module = this exe's resources.
// The python GUI sets the same .ico (gui/python/lorebound_gui).
extern "C" int lb_frame_icons(void* frame) {
    wxTopLevelWindow* w = wxDynamicCast(reinterpret_cast<wxWindow*>(frame), wxTopLevelWindow);
    if (!w) return 0;
    wxIconBundle icons(wxT("#1"), nullptr);
    if (icons.IsEmpty()) return 0;
    w->SetIcons(icons);
    return 1;
}

// The main window fits its screen's work area (owner 12-18: at 150% scaling the XRC 1280x820 frame was taller than
// the screen, so Centre put the title bar off the top: no move / close / min / max). Then centred. Twin: python app.py.
extern "C" int lb_fit_screen(void* frame) {
    wxTopLevelWindow* w = wxDynamicCast(reinterpret_cast<wxWindow*>(frame), wxTopLevelWindow);
    if (!w) return 0;
    int i = wxDisplay::GetFromWindow(w);
    wxRect a = wxDisplay(i == wxNOT_FOUND ? 0 : (unsigned)i).GetClientArea();
    wxSize s = w->GetSize();
    w->SetSize(wxMin(s.x, a.width), wxMin(s.y, a.height));
    w->CentreOnScreen();
    wxRect r = w->GetRect();
    w->Move(wxMax(r.x, a.x), wxMax(r.y, a.y));
    return 1;
}
