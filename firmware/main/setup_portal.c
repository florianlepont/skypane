/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "setup_portal.h"

#include <string.h>

#include "creds.h"
#include "setup_page.h"

/* Every sentence of the page, French then English. */
typedef struct {
    const char *title_list, *hint_list, *in_range, *other, *back;
    const char *hint_pass, *hint_open, *pass_label, *show, *save;
    const char *title_other, *name_label;
    const char *err_ssid, *err_pass;
    const char *title_done, *done_hint, *done_row, *done_row_det;
    const char *wrong_row, *wrong_row_det;
    const char *sig_strong, *sig_good, *sig_medium, *sig_weak, *open;
} fp_portal_text_t;

static const fp_portal_text_t TEXT[2] = {
    {
        "Wi-Fi du cadre", "Choisissez le réseau de votre box.",
        "Réseaux à portée du cadre", "Autre réseau…", "Autres réseaux",
        "Tapez le mot de passe de ce réseau. Il reste dans le cadre et "
        "n’est jamais envoyé sur Internet.",
        "Ce réseau est ouvert : pas de mot de passe.",
        "Mot de passe du Wi-Fi", "Afficher le mot de passe", "Enregistrer",
        "Autre réseau", "Nom du réseau",
        "Ce nom de réseau n’est pas valable (1 à 32 caractères).",
        "Le mot de passe doit faire de 8 à 63 caractères.",
        "C’est enregistré", "Le cadre se connecte à ",
        "Le cadre affiche la suite dans une minute environ",
        "Vous pouvez fermer cette page : votre téléphone revient seul sur "
        "votre Wi-Fi.",
        "Mot de passe faux ?",
        "Le cadre réaffiche son écran de configuration. Scannez à nouveau le "
        "code.",
        "Signal fort", "Signal bon", "Signal moyen", "Signal faible", "ouvert",
    },
    {
        "Frame Wi-Fi", "Choose your home network.",
        "Networks the frame can reach", "Other network…", "Other networks",
        "Type this network's password. It stays in the frame and is never "
        "sent over the Internet.",
        "This network is open: no password.",
        "Wi-Fi password", "Show password", "Save",
        "Other network", "Network name",
        "This network name is not valid (1 to 32 characters).",
        "The password must be 8 to 63 characters long.",
        "Saved", "The frame is joining ",
        "The frame shows the next step in about a minute",
        "You can close this page: your phone goes back to your Wi-Fi by "
        "itself.",
        "Wrong password?",
        "The frame shows its setup screen again. Scan the code again.",
        "Strong signal", "Good signal", "Fair signal", "Weak signal", "open",
    },
};

static const fp_portal_text_t *text(fp_portal_lang_t lang)
{
    return &TEXT[lang == FP_PORTAL_EN ? 1 : 0];
}

static char lower(char c)
{
    return (c >= 'A' && c <= 'Z') ? (char)(c - 'A' + 'a') : c;
}

fp_portal_lang_t fp_portal_lang(const char *al)
{
    if (!al) {
        return FP_PORTAL_FR;
    }
    while (*al == ' ' || *al == '\t') {
        al++;
    }
    if (lower(al[0]) == 'e' && lower(al[1]) == 'n' &&
        (al[2] == 0 || al[2] == '-' || al[2] == ',' || al[2] == ';')) {
        return FP_PORTAL_EN;
    }
    return FP_PORTAL_FR;
}

/* True when uri's path is exactly path (the query does not count). */
static bool path_is(const char *uri, const char *path)
{
    size_t n = strlen(path);
    return strncmp(uri, path, n) == 0 && (uri[n] == 0 || uri[n] == '?');
}

fp_portal_route_t fp_portal_route(const char *method, const char *uri)
{
    if (!method || !uri) {
        return FP_PORTAL_REDIRECT;
    }
    if (strcmp(method, "POST") == 0) {
        if (path_is(uri, "/bye")) {
            return FP_PORTAL_BYE;
        }
        return path_is(uri, "/save") ? FP_PORTAL_SAVE : FP_PORTAL_REDIRECT;
    }
    if (strcmp(method, "GET") != 0) {
        return FP_PORTAL_REDIRECT;
    }
    if (path_is(uri, "/")) {
        return FP_PORTAL_LIST;
    }
    if (path_is(uri, "/net")) {
        return FP_PORTAL_NETWORK;
    }
    if (path_is(uri, "/other")) {
        return FP_PORTAL_OTHER;
    }
    static const struct {
        const char *path;
        fp_portal_route_t route;
    } PAGES[] = {
        {"/done", FP_PORTAL_DONE},       {"/wifi", FP_PORTAL_WIFI},
        {"/join", FP_PORTAL_JOIN},       {"/status", FP_PORTAL_STATUS},
        {"/a320.webp", FP_PORTAL_PLANE}, {"/panel.webp", FP_PORTAL_PANEL},
    };
    for (size_t i = 0; i < sizeof PAGES / sizeof PAGES[0]; i++) {
        if (path_is(uri, PAGES[i].path)) {
            return PAGES[i].route;
        }
    }
    return FP_PORTAL_REDIRECT;
}

const char *fp_portal_query(const char *uri)
{
    const char *q = uri ? strchr(uri, '?') : NULL;
    return q ? q + 1 : "";
}

static int hex_val(char c)
{
    if (c >= '0' && c <= '9') {
        return c - '0';
    }
    c = lower(c);
    if (c >= 'a' && c <= 'f') {
        return c - 'a' + 10;
    }
    return -1;
}

/* Decodes src[0..len) into out; false on a bad escape, a control byte or
 * NUL, or a value longer than cap - 1. */
static bool decode(const char *src, size_t len, char *out, size_t cap)
{
    size_t o = 0;
    for (size_t i = 0; i < len; i++) {
        int c = (unsigned char)src[i];
        if (c == '+') {
            c = ' ';
        } else if (c == '%') {
            if (i + 2 >= len) {
                return false;
            }
            int hi = hex_val(src[i + 1]);
            int lo = hex_val(src[i + 2]);
            if (hi < 0 || lo < 0) {
                return false;
            }
            c = hi * 16 + lo;
            i += 2;
        }
        if (c < 0x20 || c == 0x7F || o + 1 >= cap) {
            return false;
        }
        out[o++] = (char)c;
    }
    out[o] = 0;
    return true;
}

/* The value of key in src as [*vs, *vs + *vlen); false when absent. */
static bool find_key(const char *src, size_t len, const char *key,
                     const char **vs, size_t *vlen)
{
    size_t klen = strlen(key);
    size_t i = 0;
    while (i < len) {
        size_t end = i;
        while (end < len && src[end] != '&') {
            end++;
        }
        if (end - i > klen && strncmp(src + i, key, klen) == 0 &&
            src[i + klen] == '=') {
            *vs = src + i + klen + 1;
            *vlen = end - i - klen - 1;
            return true;
        }
        i = end + 1;
    }
    return false;
}

bool fp_portal_param(const char *src, size_t len, const char *key, char *out,
                     size_t cap)
{
    if (!src || !key || !out || cap == 0) {
        return false;
    }
    out[0] = 0;
    const char *vs;
    size_t vlen;
    if (!find_key(src, len, key, &vs, &vlen)) {
        return false;
    }
    if (!decode(vs, vlen, out, cap)) {
        memset(out, 0, cap);
        return false;
    }
    return true;
}

fp_portal_save_t fp_portal_read_save(const char *body, size_t len,
                                     char ssid[33], char pass[65])
{
    memset(ssid, 0, 33);
    memset(pass, 0, 65);
    if (!body || !fp_portal_param(body, len, "ssid", ssid, 33) ||
        !fp_wifi_ssid_valid(ssid)) {
        memset(ssid, 0, 33);
        return FP_PORTAL_SAVE_BAD_SSID;
    }
    const char *vs;
    size_t vlen;
    /* No password field at all is an open network; a field that is there
     * must decode and pass the rule. */
    bool has_pass = find_key(body, len, "pass", &vs, &vlen);
    if (has_pass && (!fp_portal_param(body, len, "pass", pass, 65) ||
                     !fp_wifi_pass_valid(pass))) {
        memset(ssid, 0, 33);
        memset(pass, 0, 65);
        return FP_PORTAL_SAVE_BAD_PASS;
    }
    return FP_PORTAL_SAVE_OK;
}

void fp_portal_buf_init(fp_portal_buf_t *b, char *p, size_t cap)
{
    b->p = p;
    b->cap = cap;
    b->len = 0;
    b->overflow = cap == 0;
    if (cap) {
        p[0] = 0;
    }
}

static void put_n(fp_portal_buf_t *b, const char *s, size_t n)
{
    if (b->overflow) {
        return;
    }
    if (b->len + n >= b->cap) {
        b->overflow = true;
        return;
    }
    memcpy(b->p + b->len, s, n);
    b->len += n;
    b->p[b->len] = 0;
}

static void put(fp_portal_buf_t *b, const char *s)
{
    put_n(b, s, strlen(s));
}

void fp_portal_put(fp_portal_buf_t *b, const char *s)
{
    put(b, s);
}

/* Appends s with &, <, >, " and ' escaped. */
static void put_esc(fp_portal_buf_t *b, const char *s)
{
    for (; *s; s++) {
        switch (*s) {
        case '&': put(b, "&amp;"); break;
        case '<': put(b, "&lt;"); break;
        case '>': put(b, "&gt;"); break;
        case '"': put(b, "&quot;"); break;
        case '\'': put(b, "&#39;"); break;
        default: put_n(b, s, 1); break;
        }
    }
}

void fp_portal_put_esc(fp_portal_buf_t *b, const char *s)
{
    put_esc(b, s);
}

void fp_portal_put_urlenc(fp_portal_buf_t *b, const char *s)
{
    static const char HEX[] = "0123456789ABCDEF";
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        bool plain = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                     (c >= '0' && c <= '9') || c == '-' || c == '_' ||
                     c == '.' || c == '~';
        if (plain) {
            put_n(b, (const char *)&c, 1);
        } else {
            char e[3] = {'%', HEX[c >> 4], HEX[c & 15]};
            put_n(b, e, 3);
        }
    }
}

const char *fp_portal_signal_words(fp_portal_lang_t lang, int rssi)
{
    const fp_portal_text_t *t = text(lang);
    if (rssi >= -60) {
        return t->sig_strong;
    }
    if (rssi >= -70) {
        return t->sig_good;
    }
    if (rssi >= -80) {
        return t->sig_medium;
    }
    return t->sig_weak;
}

void fp_portal_page_head(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const char *title, const char *extra_css,
                         const char *extra_head)
{
    put(b, "<!DOCTYPE html><html lang=\"");
    put(b, lang == FP_PORTAL_EN ? "en" : "fr");
    put(b, "\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
           "content=\"width=device-width,initial-scale=1\"><title>");
    put_esc(b, title);
    put(b, "</title><style>" FP_SETUP_PAGE_CSS);
    put(b, extra_css ? extra_css : "");
    put(b, "</style>");
    put(b, extra_head ? extra_head : "");
    put(b, "</head><body><main><p class=\"brand\">" FP_SETUP_ICON_LOGO
           "SkyPane</p>");
}

static void page_head(fp_portal_buf_t *b, fp_portal_lang_t lang,
                      const char *title)
{
    fp_portal_page_head(b, lang, title, NULL, NULL);
}

void fp_portal_page_tail(fp_portal_buf_t *b, bool script)
{
    put(b, "</main>");
    if (script) {
        put(b, "<script>" FP_SETUP_PAGE_JS "</script>");
    }
    put(b, "</body></html>");
}

static void title_block(fp_portal_buf_t *b, const char *title, const char *hint)
{
    put(b, "<h1>");
    put_esc(b, title);
    put(b, "</h1><p class=\"hint\">");
    put_esc(b, hint);
    put(b, "</p>");
}

/* True when name already appears among the first n entries. */
static bool seen_before(const fp_portal_net_t *nets, size_t n, const char *name)
{
    for (size_t i = 0; i < n; i++) {
        if (nets[i].ssid && strcmp(nets[i].ssid, name) == 0) {
            return true;
        }
    }
    return false;
}

bool fp_portal_row_shown(const fp_portal_net_t *nets, size_t i)
{
    const char *name = nets[i].ssid;
    return fp_wifi_ssid_valid(name) && !seen_before(nets, i, name);
}

static void net_row(fp_portal_buf_t *b, fp_portal_lang_t lang,
                    const fp_portal_net_t *net)
{
    put(b, "<li><a href=\"/net?s=");
    fp_portal_put_urlenc(b, net->ssid);
    if (net->open) {
        put(b, "&amp;o=1");
    }
    put(b, "\"><span class=\"chip\">" FP_SETUP_ICON_RADIO "</span><span class=\"txt\">"
           "<span class=\"lbl\">");
    put_esc(b, net->ssid);
    put(b, "</span><span class=\"det\">");
    put_esc(b, fp_portal_signal_words(lang, net->rssi));
    if (net->open) {
        put(b, " · ");
        put_esc(b, text(lang)->open);
    }
    put(b, "</span></span>" FP_SETUP_ICON_NEXT "</a></li>");
}

void fp_portal_page_list(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const fp_portal_net_t *nets, size_t n)
{
    const fp_portal_text_t *t = text(lang);
    page_head(b, lang, t->title_list);
    title_block(b, t->title_list, t->hint_list);
    put(b, "<h2>");
    put_esc(b, t->in_range);
    put(b, "</h2><ul>");
    size_t rows = 0;
    for (size_t i = 0; nets && i < n && rows < FP_PORTAL_MAX_ROWS; i++) {
        if (!fp_portal_row_shown(nets, i)) {
            continue;
        }
        net_row(b, lang, &nets[i]);
        rows++;
    }
    put(b, "<li><a href=\"/other\"><span class=\"chip\">" FP_SETUP_ICON_PLUS
           "</span><span class=\"txt\"><span class=\"lbl\">");
    put_esc(b, t->other);
    put(b, "</span></span>" FP_SETUP_ICON_NEXT "</a></li></ul>");
    fp_portal_page_tail(b, false);
}

static void error_line(fp_portal_buf_t *b, fp_portal_lang_t lang, int err)
{
    if (err == FP_PORTAL_SAVE_BAD_SSID || err == FP_PORTAL_SAVE_BAD_PASS) {
        put(b, "<p class=\"err\" role=\"alert\">");
        put_esc(b, err == FP_PORTAL_SAVE_BAD_SSID ? text(lang)->err_ssid
                                                  : text(lang)->err_pass);
        put(b, "</p>");
    }
}

static void back_link(fp_portal_buf_t *b, fp_portal_lang_t lang)
{
    put(b, "<a class=\"back\" href=\"/\">" FP_SETUP_ICON_BACK);
    put_esc(b, text(lang)->back);
    put(b, "</a>");
}

static void password_rows(fp_portal_buf_t *b, const fp_portal_text_t *t)
{
    put(b, "<li><span class=\"field\"><label for=\"pw\">");
    put_esc(b, t->pass_label);
    put(b, "</label><input type=\"password\" id=\"pw\" name=\"pass\" "
           "minlength=\"8\" maxlength=\"63\" autocomplete=\"off\" "
           "autocapitalize=\"none\" spellcheck=\"false\" required></span></li>"
           "<li hidden><div><span class=\"txt\"><label for=\"sw\" class=\"lbl\" "
           "style=\"margin:0\">");
    put_esc(b, t->show);
    put(b, "</label></span><input type=\"checkbox\" class=\"sw\" id=\"sw\">"
           "</div></li>");
}

void fp_portal_page_network(fp_portal_buf_t *b, fp_portal_lang_t lang,
                            const char *ssid, bool open, int err)
{
    const fp_portal_text_t *t = text(lang);
    page_head(b, lang, ssid);
    back_link(b, lang);
    title_block(b, ssid, open ? t->hint_open : t->hint_pass);
    error_line(b, lang, err);
    put(b, "<form method=\"post\" action=\"/save\"><input type=\"hidden\" "
           "name=\"ssid\" value=\"");
    put_esc(b, ssid);
    put(b, "\">");
    if (!open) {
        put(b, "<ul>");
        password_rows(b, t);
        put(b, "</ul>");
    }
    put(b, "<button type=\"submit\">");
    put_esc(b, t->save);
    put(b, "</button></form>");
    fp_portal_page_tail(b, !open);
}

void fp_portal_page_other(fp_portal_buf_t *b, fp_portal_lang_t lang, int err)
{
    const fp_portal_text_t *t = text(lang);
    page_head(b, lang, t->title_other);
    back_link(b, lang);
    title_block(b, t->title_other, t->hint_pass);
    error_line(b, lang, err);
    put(b, "<form method=\"post\" action=\"/save\"><ul><li><span class=\"field\">"
           "<label for=\"nm\">");
    put_esc(b, t->name_label);
    put(b, "</label><input type=\"text\" id=\"nm\" name=\"ssid\" maxlength=\"32\" "
           "autocomplete=\"off\" autocapitalize=\"none\" spellcheck=\"false\" "
           "required></span></li>");
    password_rows(b, t);
    put(b, "</ul><button type=\"submit\">");
    put_esc(b, t->save);
    put(b, "</button></form>");
    fp_portal_page_tail(b, true);
}

static void done_row(fp_portal_buf_t *b, bool ok, const char *lbl,
                     const char *det)
{
    put(b, ok ? "<li><div><span class=\"chip ok\">" FP_SETUP_ICON_CHECK
              : "<li><div><span class=\"chip\">" FP_SETUP_ICON_INFO);
    put(b, "</span><span class=\"txt\"><span class=\"lbl\">");
    put_esc(b, lbl);
    put(b, "</span><span class=\"det\">");
    put_esc(b, det);
    put(b, "</span></span></div></li>");
}

void fp_portal_page_done(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const char *ssid)
{
    const fp_portal_text_t *t = text(lang);
    page_head(b, lang, t->title_done);
    put(b, "<h1>");
    put_esc(b, t->title_done);
    put(b, "</h1><p class=\"hint\">");
    put_esc(b, t->done_hint);
    put_esc(b, ssid ? ssid : "");
    put(b, ".</p><ul>");
    done_row(b, true, t->done_row, t->done_row_det);
    done_row(b, false, t->wrong_row, t->wrong_row_det);
    put(b, "</ul>");
    fp_portal_page_tail(b, false);
}
