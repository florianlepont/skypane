/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
#include "wizard_portal.h"

#include <stdio.h>
#include <string.h>

#include "setup_page.h"
#include "validate.h"
#include "wizard_page.h"

/* Every sentence of the pages, French then English. A name in quotes is
 * written between the _pre and _post halves. */
typedef struct {
    const char *depart, *city, *welcome, *welcome_line, *start;
    const char *wifi_title, *wifi_hint, *other, *step_pre, *step_mid, *back;
    const char *pass_title, *net_pre, *net_post, *open_hint, *pass_label;
    const char *connect, *other_title, *name_label, *err_ssid, *err_pass;
    const char *trying_title, *trying_pre, *trying_post;
    const char *ok_title, *ok_pre, *ok_post, *go;
    const char *refused_title, *refused_hint, *lost_title, *lost_hint, *retry;
    const char *sig_strong, *sig_good, *sig_weak, *open;
    const char *fin_title, *fin_line;
} fp_wizard_text_t;

static const fp_wizard_text_t TEXT[2] = {
    {
        "DÉPART", "NEW<br>YORK", "Bienvenue",
        "Votre cadre va montrer l’avion qui décolle ou atterrit près de chez "
        "vous.",
        "Commencer",
        "Votre Wi-Fi", "Celui de la pièce où sera le cadre.", "Autre réseau…",
        "Étape ", " sur ", "Retour",
        "Mot de passe", "Du réseau « ", " ».",
        "Ce réseau est ouvert : pas de mot de passe.", "Mot de passe",
        "Connecter le cadre", "Autre réseau", "Nom du réseau",
        "Ce nom de réseau n’est pas valable (1 à 32 caractères).",
        "Le mot de passe doit faire de 8 à 63 caractères.",
        "Connexion du cadre…", "Au réseau « ", " ». Quelques secondes.",
        "Le cadre est connecté", "Sur le réseau « ", " ».", "Continuer",
        "Mot de passe refusé", "Vérifiez-le et réessayez.",
        "Réseau introuvable", "Rapprochez le cadre de la box et réessayez.",
        "Réessayer",
        "Signal fort", "Signal moyen", "Signal faible", "ouvert",
        "C’est terminé", "Votre première image arrive sur le cadre.",
    },
    {
        "DEPARTURE", "NEW<br>YORK", "Welcome",
        "Your frame will show the plane taking off or landing near you.",
        "Start",
        "Your Wi-Fi", "The one in the room where the frame will be.",
        "Other network…", "Step ", " of ", "Back",
        "Password", "For the network “", "”.",
        "This network is open: no password.", "Password",
        "Connect the frame", "Other network", "Network name",
        "This network name is not valid (1 to 32 characters).",
        "The password must be 8 to 63 characters long.",
        "Connecting the frame…", "To the network “", "”. A few seconds.",
        "The frame is connected", "On the network “", "”.", "Continue",
        "Password refused", "Check it and try again.",
        "Network not found", "Move the frame closer to the router and try "
        "again.",
        "Try again",
        "Strong signal", "Fair signal", "Weak signal", "open",
        "All done", "Your first picture is on its way to the frame.",
    },
};

static const fp_wizard_text_t *text(fp_portal_lang_t lang)
{
    return &TEXT[lang == FP_PORTAL_EN ? 1 : 0];
}

#define put     fp_portal_put
#define put_esc fp_portal_put_esc

const char *fp_wizard_join_token(fp_wizard_join_t s)
{
    switch (s) {
    case FP_WIZARD_JOIN_TRYING:
        return "trying";
    case FP_WIZARD_JOIN_JOINED:
        return "joined";
    case FP_WIZARD_JOIN_REFUSED:
        return "refused";
    case FP_WIZARD_JOIN_NOT_FOUND:
        return "not_found";
    default:
        return "none";
    }
}

fp_wizard_join_t fp_wizard_join_from_reason(int reason)
{
    if (reason == 0 || reason == 201 || (reason >= 210 && reason <= 212)) {
        return FP_WIZARD_JOIN_NOT_FOUND;
    }
    return FP_WIZARD_JOIN_REFUSED;
}

bool fp_wizard_continue_url(char *out, size_t cap, const char *origin,
                            const char *token)
{
    if (!out || cap == 0) {
        return false;
    }
    out[0] = 0;
    if (!origin || !token || !fp_companion_origin_valid(origin) ||
        !fp_claim_token_valid(token)) {
        return false;
    }
    int n = snprintf(out, cap, "%s/welcome?t=%s&w=1", origin, token);
    if (n < 0 || (size_t)n >= cap) {
        memset(out, 0, cap);
        return false;
    }
    return true;
}

static void head(fp_portal_buf_t *b, fp_portal_lang_t lang, const char *title,
                 const char *extra_head)
{
    fp_portal_page_head(b, lang, title, FP_WIZARD_PAGE_CSS, extra_head);
}

static void tail(fp_portal_buf_t *b, const char *script)
{
    put(b, "</main>");
    if (script) {
        put(b, "<script>");
        put(b, script);
        put(b, "</script>");
    }
    put(b, "</body></html>");
}

/* The step bar, then the row under it: Back (none when back_path is
 * NULL) to the fixed back_path followed by back_ssid percent-encoded,
 * then "Étape N sur 8". */
static void step_bar(fp_portal_buf_t *b, fp_portal_lang_t lang, int step,
                     const char *back_path, const char *back_ssid)
{
    const fp_wizard_text_t *t = text(lang);
    put(b, "<div class=\"steps\" aria-hidden=\"true\">");
    for (int k = 1; k <= FP_WIZARD_STEPS; k++) {
        put(b, k <= step ? "<span class=\"on\"></span>" : "<span></span>");
    }
    put(b, "</div><div class=\"nav\">");
    if (back_path) {
        put(b, "<a class=\"back\" href=\"");
        put(b, back_path);
        if (back_ssid) {
            fp_portal_put_urlenc(b, back_ssid);
        }
        put(b, "\">" FP_SETUP_ICON_BACK);
        put_esc(b, t->back);
        put(b, "</a>");
    }
    char n[24];
    snprintf(n, sizeof n, "%d%s%d", step, t->step_mid, FP_WIZARD_STEPS);
    put(b, "<p class=\"stepno\">");
    put_esc(b, t->step_pre);
    put_esc(b, n);
    put(b, "</p></div>");
}

/* The title and its one muted line, the line optionally quoting a name. */
static void title_block(fp_portal_buf_t *b, const char *title, const char *pre,
                        const char *name, const char *post)
{
    put(b, "<h1>");
    put_esc(b, title);
    put(b, "</h1><p class=\"hint\">");
    put_esc(b, pre);
    if (name) {
        put_esc(b, name);
        put_esc(b, post);
    }
    put(b, "</p>");
}

void fp_wizard_page_welcome(fp_portal_buf_t *b, fp_portal_lang_t lang)
{
    const fp_wizard_text_t *t = text(lang);
    head(b, lang, t->welcome, NULL);
    put(b, "<div class=\"hero\"><div class=\"mini\" aria-hidden=\"true\">"
           "<div class=\"scr\"><span class=\"k\">");
    put(b, t->depart);
    put(b, "</span><span class=\"city\">");
    put(b, t->city); /* fixed text with its <br> */
    put(b, "</span><span class=\"fl\">AF1789</span><img class=\"fly\" "
           "src=\"/a320.webp\" alt=\"\"></div></div>");
    title_block(b, t->welcome, t->welcome_line, NULL, NULL);
    put(b, "<a class=\"btn\" href=\"/wifi\">");
    put_esc(b, t->start);
    put(b, "</a></div>");
    tail(b, NULL);
}

/* The Wi-Fi mark with its arcs drawn by signal strength. */
static void signal_mark(fp_portal_buf_t *b, int rssi)
{
    const char *outer = rssi >= -60 ? "1" : ".3";
    const char *inner = rssi >= -75 ? "1" : ".3";
    put(b, FP_WIZARD_SIGNAL_OPEN "<path d=\"M3 8Q10 2 17 8\" opacity=\"");
    put(b, outer);
    put(b, "\"/><path d=\"M5.5 11Q10 7.5 14.5 11\" opacity=\"");
    put(b, inner);
    put(b, "\"/>" FP_WIZARD_SIGNAL_DOT);
}

static const char *signal_words(const fp_wizard_text_t *t, int rssi)
{
    return rssi >= -60 ? t->sig_strong : rssi >= -75 ? t->sig_good : t->sig_weak;
}

static void wifi_row(fp_portal_buf_t *b, const fp_wizard_text_t *t,
                     const fp_portal_net_t *net)
{
    put(b, "<li><a href=\"/net?s=");
    fp_portal_put_urlenc(b, net->ssid);
    if (net->open) {
        put(b, "&amp;o=1");
    }
    put(b, "\"><span class=\"chip\">");
    signal_mark(b, net->rssi);
    put(b, "</span><span class=\"txt\"><span class=\"lbl\">");
    put_esc(b, net->ssid);
    put(b, "</span><span class=\"vh\">");
    put_esc(b, signal_words(t, net->rssi));
    if (net->open) {
        put(b, ", ");
        put_esc(b, t->open);
    }
    put(b, "</span></span>");
    if (!net->open) {
        put(b, FP_WIZARD_ICON_LOCK);
    }
    put(b, FP_SETUP_ICON_NEXT "</a></li>");
}

void fp_wizard_page_wifi(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const fp_portal_net_t *nets, size_t n)
{
    const fp_wizard_text_t *t = text(lang);
    head(b, lang, t->wifi_title, NULL);
    step_bar(b, lang, 1, "/", NULL);
    title_block(b, t->wifi_title, t->wifi_hint, NULL, NULL);
    put(b, "<ul>");
    size_t rows = 0;
    for (size_t i = 0; nets && i < n && rows < FP_PORTAL_MAX_ROWS; i++) {
        if (fp_portal_row_shown(nets, i)) {
            wifi_row(b, t, &nets[i]);
            rows++;
        }
    }
    put(b, "<li><a href=\"/other\"><span class=\"chip\">");
    signal_mark(b, -100);
    put(b, "</span><span class=\"txt\"><span class=\"lbl\">");
    put_esc(b, t->other);
    put(b, "</span></span>" FP_SETUP_ICON_NEXT "</a></li></ul>");
    tail(b, NULL);
}

static void error_line(fp_portal_buf_t *b, const fp_wizard_text_t *t, int err)
{
    if (err == FP_PORTAL_SAVE_BAD_SSID || err == FP_PORTAL_SAVE_BAD_PASS) {
        put(b, "<p class=\"err\" role=\"alert\">");
        put_esc(b, err == FP_PORTAL_SAVE_BAD_SSID ? t->err_ssid : t->err_pass);
        put(b, "</p>");
    }
}

static void password_field(fp_portal_buf_t *b, const fp_wizard_text_t *t)
{
    put(b, "<input type=\"password\" name=\"pass\" aria-label=\"");
    put_esc(b, t->pass_label);
    put(b, "\" placeholder=\"");
    put_esc(b, t->pass_label);
    put(b, "\" minlength=\"8\" maxlength=\"63\" autocomplete=\"off\" "
           "autocapitalize=\"none\" spellcheck=\"false\" required>");
}

static void connect_button(fp_portal_buf_t *b, const fp_wizard_text_t *t)
{
    put(b, "<button type=\"submit\">");
    put_esc(b, t->connect);
    put(b, "</button></form>");
}

void fp_wizard_page_password(fp_portal_buf_t *b, fp_portal_lang_t lang,
                             const char *ssid, bool open, int err)
{
    const fp_wizard_text_t *t = text(lang);
    head(b, lang, t->pass_title, NULL);
    step_bar(b, lang, 2, "/wifi", NULL);
    if (open) {
        title_block(b, ssid, t->open_hint, NULL, NULL);
    } else {
        title_block(b, t->pass_title, t->net_pre, ssid, t->net_post);
    }
    error_line(b, t, err);
    put(b, "<form class=\"card\" method=\"post\" action=\"/save\">"
           "<input type=\"hidden\" name=\"ssid\" value=\"");
    put_esc(b, ssid);
    put(b, "\">");
    if (!open) {
        password_field(b, t);
    }
    connect_button(b, t);
    tail(b, NULL);
}

void fp_wizard_page_other(fp_portal_buf_t *b, fp_portal_lang_t lang, int err)
{
    const fp_wizard_text_t *t = text(lang);
    head(b, lang, t->other_title, NULL);
    step_bar(b, lang, 2, "/wifi", NULL);
    put(b, "<h1>");
    put_esc(b, t->other_title);
    put(b, "</h1>");
    error_line(b, t, err);
    put(b, "<form class=\"card\" method=\"post\" action=\"/save\">"
           "<input type=\"text\" name=\"ssid\" aria-label=\"");
    put_esc(b, t->name_label);
    put(b, "\" placeholder=\"");
    put_esc(b, t->name_label);
    put(b, "\" maxlength=\"32\" autocomplete=\"off\" autocapitalize=\"none\" "
           "spellcheck=\"false\" required>");
    password_field(b, t);
    connect_button(b, t);
    tail(b, NULL);
}

static void join_trying(fp_portal_buf_t *b, const fp_wizard_text_t *t,
                        const char *ssid)
{
    put(b, FP_WIZARD_MARK_WAIT);
    title_block(b, t->trying_title, t->trying_pre, ssid, t->trying_post);
    put(b, "</div>");
}

static void join_ok(fp_portal_buf_t *b, const fp_wizard_text_t *t,
                    const char *ssid, const char *continue_url)
{
    put(b, FP_WIZARD_MARK_OK);
    title_block(b, t->ok_title, t->ok_pre, ssid, t->ok_post);
    if (continue_url && continue_url[0]) {
        put(b, "<a class=\"btn\" id=\"go\" href=\"");
        put_esc(b, continue_url);
        put(b, "\">");
        put_esc(b, t->go);
        put(b, "</a>");
    }
    put(b, "</div>");
}

static void join_failed(fp_portal_buf_t *b, const fp_wizard_text_t *t,
                        const char *ssid, bool refused)
{
    put(b, FP_WIZARD_MARK_NO);
    title_block(b, refused ? t->refused_title : t->lost_title,
                refused ? t->refused_hint : t->lost_hint, NULL, NULL);
    put(b, "<a class=\"btn\" href=\"/net?s=");
    fp_portal_put_urlenc(b, ssid);
    put(b, "\">");
    put_esc(b, t->retry);
    put(b, "</a></div>");
}

void fp_wizard_page_join(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const char *ssid, fp_wizard_join_t s,
                         const char *continue_url)
{
    const fp_wizard_text_t *t = text(lang);
    const char *name = ssid ? ssid : "";
    bool trying = s == FP_WIZARD_JOIN_TRYING || s == FP_WIZARD_JOIN_NONE;
    const char *title = trying ? t->trying_title
                        : s == FP_WIZARD_JOIN_JOINED ? t->ok_title
                        : s == FP_WIZARD_JOIN_REFUSED ? t->refused_title
                                                      : t->lost_title;
    head(b, lang, title, trying ? FP_WIZARD_JOIN_NOSCRIPT : NULL);
    /* Back leads to the password page, except once joined: the frame is
     * done with its own pages. */
    step_bar(b, lang, 3, s == FP_WIZARD_JOIN_JOINED ? NULL : "/net?s=",
             s == FP_WIZARD_JOIN_JOINED ? NULL : name);
    put(b, "<div class=\"hero\">");
    if (trying) {
        join_trying(b, t, name);
        tail(b, FP_WIZARD_JOIN_JS);
    } else if (s == FP_WIZARD_JOIN_JOINED) {
        join_ok(b, t, name, continue_url);
        tail(b, NULL);
    } else {
        join_failed(b, t, name, s == FP_WIZARD_JOIN_REFUSED);
        tail(b, NULL);
    }
}

void fp_wizard_page_fin(fp_portal_buf_t *b, fp_portal_lang_t lang)
{
    const fp_wizard_text_t *t = text(lang);
    head(b, lang, t->fin_title, NULL);
    put(b, "<div class=\"hero\">" FP_WIZARD_MARK_OK);
    title_block(b, t->fin_title, t->fin_line, NULL, NULL);
    put(b, "</div>");
    tail(b, NULL);
}

void fp_wizard_status_json(fp_portal_buf_t *b, fp_wizard_join_t s)
{
    put(b, "{\"state\":\"");
    put(b, fp_wizard_join_token(s));
    put(b, "\"}");
}
