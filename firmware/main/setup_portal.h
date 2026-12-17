/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The setup page the frame serves on its own access point: request
 * routing, the query and form parsing, the checks of what was typed, and
 * the HTML of each step (choose a network, type its password, done), in
 * French or English from the phone's Accept-Language. Pure C11, no
 * ESP-IDF: host-tested by firmware/tests/test_setup_portal.c; wifi_setup.c
 * feeds it requests and the scan, and stores what it accepts through
 * wifi_overlay.h. The password is never written into a page, a log line or
 * a redirect. Every network name is HTML-escaped in text and
 * percent-encoded in links: a nearby network can be named by anyone. */
#pragma once

#include <stdbool.h>
#include <stddef.h>

typedef enum {
    FP_PORTAL_FR = 0,
    FP_PORTAL_EN,
} fp_portal_lang_t;

/* French unless the first language the browser names is not French and
 * is English; anything else (or no header) gives French. */
fp_portal_lang_t fp_portal_lang(const char *accept_language);

typedef enum {
    FP_PORTAL_LIST = 0, /* GET /: networks in range */
    FP_PORTAL_NETWORK,  /* GET /net?s=<ssid>[&o=1]: password of one network */
    FP_PORTAL_OTHER,    /* GET /other: a network typed by name */
    FP_PORTAL_SAVE,     /* POST /save */
    FP_PORTAL_DONE,     /* GET /done?s=<ssid> */
    FP_PORTAL_WIFI,     /* GET /wifi: the network list of a first setup */
    FP_PORTAL_JOIN,     /* GET /join?s=<ssid>: the trial join's page */
    FP_PORTAL_STATUS,   /* GET /status: the trial join's state, JSON */
    FP_PORTAL_FIN,      /* GET /fin: OK on the joined page, the frame lets go */
    FP_PORTAL_PLANE,    /* GET /a320.webp */
    FP_PORTAL_PANEL,    /* GET /panel.webp */
    FP_PORTAL_REDIRECT, /* anything else, the phones' probe paths included:
                         * 302 to the page, which is what makes a phone
                         * show it as a sign-in page */
} fp_portal_route_t;

fp_portal_route_t fp_portal_route(const char *method, const char *uri);

/* The decoded value of `key` in a query string or a form body
 * (`a=1&b=2`, `+` for a space, `%XX` escapes). False when the key is
 * absent, an escape is malformed, the value decodes to a control byte or
 * NUL, or it does not fit in cap - 1 bytes. */
bool fp_portal_param(const char *src, size_t len, const char *key, char *out,
                     size_t cap);

/* The query part of a URI ("" when there is none). */
const char *fp_portal_query(const char *uri);

typedef enum {
    FP_PORTAL_SAVE_OK = 0,
    FP_PORTAL_SAVE_BAD_SSID,
    FP_PORTAL_SAVE_BAD_PASS,
} fp_portal_save_t;

/* Reads `ssid` and `pass` from a form body and checks them with the
 * creds.h rules (the same as firmware/provision.sh). ssid needs 33 bytes,
 * pass 65; both are emptied unless the result is FP_PORTAL_SAVE_OK. A
 * missing password field reads as an open network. */
fp_portal_save_t fp_portal_read_save(const char *body, size_t len,
                                     char ssid[33], char pass[65]);

/* One network from the scan. */
typedef struct {
    const char *ssid;
    int rssi;  /* dBm */
    bool open; /* no password */
} fp_portal_net_t;

/* Output buffer for a page. overflow is set, and the text cut, when the
 * page does not fit; the caller then answers 500 instead of a cut page. */
typedef struct {
    char *p;
    size_t cap;
    size_t len;
    bool overflow;
} fp_portal_buf_t;

void fp_portal_buf_init(fp_portal_buf_t *b, char *p, size_t cap);

/* At most this many rows on the list page: the strongest first, each name
 * once, hidden networks (empty name) left out. */
#define FP_PORTAL_MAX_ROWS 12

/* Size of the buffer a page is built in. The longest page, the first-setup
 * network list with FP_PORTAL_MAX_ROWS names of 32 characters that all
 * need escaping, is about 21 KB; a page that does not fit answers 500,
 * which the phone shows as a blank page. */
#define FP_PORTAL_PAGE_CAP (32 * 1024)

/* nets as the scan returns them, strongest first. */
void fp_portal_page_list(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const fp_portal_net_t *nets, size_t n);

/* The password page of one network. err: 0 none, otherwise the
 * fp_portal_save_t that sent the user back. */
void fp_portal_page_network(fp_portal_buf_t *b, fp_portal_lang_t lang,
                            const char *ssid, bool open, int err);

/* A network typed by name, for a hidden network or one not in the list. */
void fp_portal_page_other(fp_portal_buf_t *b, fp_portal_lang_t lang, int err);

void fp_portal_page_done(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const char *ssid);

/* "Signal fort" ... "Signal faible" for an RSSI in dBm. */
const char *fp_portal_signal_words(fp_portal_lang_t lang, int rssi);

/* Appends s percent-encoded for a query value. */
void fp_portal_put_urlenc(fp_portal_buf_t *b, const char *s);

/* Appends s as it is, or HTML-escaped (&, <, >, " and '). */
void fp_portal_put(fp_portal_buf_t *b, const char *s);
void fp_portal_put_esc(fp_portal_buf_t *b, const char *s);

/* The page's start (doctype, head with the stylesheet plus extra_css,
 * extra_head inside the head, brand line) and its end, with the
 * show-password script when script is true. extra_css and extra_head are
 * fixed text, never request data; either may be NULL. */
void fp_portal_page_head(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const char *title, const char *extra_css,
                         const char *extra_head);
void fp_portal_page_tail(fp_portal_buf_t *b, bool script);

/* True when the scan's entry i gets a row on a list page: a valid name
 * not already listed by a stronger entry. */
bool fp_portal_row_shown(const fp_portal_net_t *nets, size_t i);
