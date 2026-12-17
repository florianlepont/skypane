/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the setup page logic (firmware/main/setup_portal.c):
 * language choice, routing (the phones' probe paths included), query and
 * form decoding, the checks of what was typed, and the pages, with hostile
 * network names.
 * HOST_TEST_DEPS: creds.c */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/setup_portal.h"

static char page[FP_PORTAL_PAGE_CAP];

static void lang_cases(void)
{
    assert(fp_portal_lang(NULL) == FP_PORTAL_FR);
    assert(fp_portal_lang("") == FP_PORTAL_FR);
    assert(fp_portal_lang("fr-FR,fr;q=0.9,en;q=0.8") == FP_PORTAL_FR);
    assert(fp_portal_lang("en-GB,en;q=0.9") == FP_PORTAL_EN);
    assert(fp_portal_lang("EN") == FP_PORTAL_EN);
    assert(fp_portal_lang("de-DE,en;q=0.5") == FP_PORTAL_FR);
    assert(fp_portal_lang("eng") == FP_PORTAL_FR);
}

static void route_cases(void)
{
    assert(fp_portal_route("GET", "/") == FP_PORTAL_LIST);
    assert(fp_portal_route("GET", "/?x=1") == FP_PORTAL_LIST);
    assert(fp_portal_route("GET", "/net?s=home") == FP_PORTAL_NETWORK);
    assert(fp_portal_route("GET", "/other") == FP_PORTAL_OTHER);
    assert(fp_portal_route("GET", "/done?s=home") == FP_PORTAL_DONE);
    assert(fp_portal_route("POST", "/save") == FP_PORTAL_SAVE);
    assert(fp_portal_route("GET", "/wifi") == FP_PORTAL_WIFI);
    assert(fp_portal_route("GET", "/join?s=home") == FP_PORTAL_JOIN);
    assert(fp_portal_route("GET", "/status") == FP_PORTAL_STATUS);
    assert(fp_portal_route("GET", "/fin") == FP_PORTAL_FIN);
    assert(fp_portal_route("POST", "/fin") == FP_PORTAL_REDIRECT);
    assert(fp_portal_route("POST", "/bye") == FP_PORTAL_REDIRECT);
    assert(fp_portal_route("GET", "/a320.webp") == FP_PORTAL_PLANE);
    assert(fp_portal_route("GET", "/panel.webp") == FP_PORTAL_REDIRECT);
    assert(fp_portal_route("GET", "/wifi/x") == FP_PORTAL_REDIRECT);
    assert(fp_portal_route("GET", "/save") == FP_PORTAL_REDIRECT);
    assert(fp_portal_route("POST", "/") == FP_PORTAL_REDIRECT);
    assert(fp_portal_route("PUT", "/save") == FP_PORTAL_REDIRECT);
    assert(fp_portal_route(NULL, "/") == FP_PORTAL_REDIRECT);
    /* Probe paths of iOS, Android and Windows: redirected to the page. */
    const char *probes[] = {
        "/hotspot-detect.html", "/library/test/success.html", "/generate_204",
        "/gen_204", "/connecttest.txt", "/ncsi.txt", "/redirect", "/netcheck",
        "/networks", "/donex",
    };
    for (size_t i = 0; i < sizeof probes / sizeof probes[0]; i++) {
        assert(fp_portal_route("GET", probes[i]) == FP_PORTAL_REDIRECT);
    }
    assert(strcmp(fp_portal_query("/net?s=a&o=1"), "s=a&o=1") == 0);
    assert(strcmp(fp_portal_query("/net"), "") == 0);
}

static void param_cases(void)
{
    char out[33];
    const char *q = "s=My+Box%20%C3%A9&o=1&empty=";
    assert(fp_portal_param(q, strlen(q), "s", out, sizeof out));
    assert(strcmp(out, "My Box \xC3\xA9") == 0);
    assert(fp_portal_param(q, strlen(q), "o", out, sizeof out) && strcmp(out, "1") == 0);
    assert(fp_portal_param(q, strlen(q), "empty", out, sizeof out) && out[0] == 0);
    assert(!fp_portal_param(q, strlen(q), "missing", out, sizeof out));
    assert(!fp_portal_param(q, strlen(q), "e", out, sizeof out)); /* prefix of a key */

    const char *bad[] = {"s=%4", "s=%zz", "s=%00", "s=a%0Ab", "s=%7F", "s=%"};
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        assert(!fp_portal_param(bad[i], strlen(bad[i]), "s", out, sizeof out));
        assert(out[0] == 0);
    }
    char longq[80] = "s=";
    memset(longq + 2, 'a', 33);
    assert(!fp_portal_param(longq, strlen(longq), "s", out, sizeof out)); /* 33 > 32 */
    longq[2 + 32] = 0;
    assert(fp_portal_param(longq, strlen(longq), "s", out, sizeof out)); /* 32 fits */
}

static fp_portal_save_t save(const char *body, char ssid[33], char pass[65])
{
    return fp_portal_read_save(body, strlen(body), ssid, pass);
}

static void save_cases(void)
{
    char ssid[33];
    char pass[65];
    assert(save("ssid=Livebox-7A2C&pass=motdepassebox", ssid, pass) == FP_PORTAL_SAVE_OK);
    assert(strcmp(ssid, "Livebox-7A2C") == 0 && strcmp(pass, "motdepassebox") == 0);
    /* A password with the form's own separators, percent-encoded. */
    assert(save("ssid=a&pass=p%26ss%3Dw%2Bord", ssid, pass) == FP_PORTAL_SAVE_OK);
    assert(strcmp(pass, "p&ss=w+ord") == 0);
    assert(save("ssid=open+cafe", ssid, pass) == FP_PORTAL_SAVE_OK && pass[0] == 0);
    assert(save("ssid=x&pass=1234567", ssid, pass) == FP_PORTAL_SAVE_BAD_PASS);
    assert(ssid[0] == 0 && pass[0] == 0);
    assert(save("ssid=x&pass=12345678", ssid, pass) == FP_PORTAL_SAVE_OK);
    char body[160] = "ssid=x&pass=";
    memset(body + 12, 'p', 63);
    assert(save(body, ssid, pass) == FP_PORTAL_SAVE_OK); /* 63 characters */
    body[12 + 63] = 'p';
    assert(save(body, ssid, pass) == FP_PORTAL_SAVE_BAD_PASS); /* 64 */
    assert(save("pass=12345678", ssid, pass) == FP_PORTAL_SAVE_BAD_SSID);
    assert(save("ssid=&pass=12345678", ssid, pass) == FP_PORTAL_SAVE_BAD_SSID);
    assert(save("ssid=a%0Ab&pass=12345678", ssid, pass) == FP_PORTAL_SAVE_BAD_SSID);
    assert(save("ssid=x&pass=%zz345678", ssid, pass) == FP_PORTAL_SAVE_BAD_PASS);
    assert(fp_portal_read_save(NULL, 0, ssid, pass) == FP_PORTAL_SAVE_BAD_SSID);
}

static size_t count(const char *hay, const char *needle)
{
    size_t n = 0;
    for (const char *p = strstr(hay, needle); p; p = strstr(p + 1, needle)) {
        n++;
    }
    return n;
}

static void list_cases(void)
{
    fp_portal_buf_t b;
    fp_portal_net_t nets[20] = {
        {"Livebox-7A2C", -50, false},
        {"<script>alert(1)</script>", -62, false},
        {"Livebox-7A2C", -75, false}, /* second access point: shown once */
        {"", -40, false},             /* hidden network: left out */
        {"Café \"de\" la gare & co", -85, true},
    };
    char names[15][12];
    for (int i = 5; i < 20; i++) {
        snprintf(names[i - 5], sizeof names[0], "Voisin-%d", i);
        nets[i].ssid = names[i - 5];
        nets[i].rssi = -90;
    }
    fp_portal_buf_init(&b, page, sizeof page);
    fp_portal_page_list(&b, FP_PORTAL_FR, nets, 20);
    assert(!b.overflow);
    assert(strstr(page, "<!DOCTYPE html>") == page);
    assert(strstr(page, "lang=\"fr\""));
    assert(strstr(page, "Wi-Fi du cadre"));
    assert(count(page, ">Livebox-7A2C<") == 1);
    assert(!strstr(page, "<script>alert"));
    assert(strstr(page, "&lt;script&gt;alert(1)&lt;/script&gt;"));
    assert(strstr(page, "/net?s=%3Cscript%3Ealert%281%29%3C%2Fscript%3E\""));
    assert(strstr(page, "Café &quot;de&quot; la gare &amp; co"));
    assert(strstr(page, "&amp;o=1"));
    assert(strstr(page, "Signal faible · ouvert"));
    assert(count(page, "href=\"/net?s=") == FP_PORTAL_MAX_ROWS);
    assert(strstr(page, "href=\"/other\""));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_portal_page_list(&b, FP_PORTAL_EN, NULL, 0);
    assert(!b.overflow && strstr(page, "lang=\"en\"") && strstr(page, "Other network"));

    char tiny[64];
    fp_portal_buf_init(&b, tiny, sizeof tiny);
    fp_portal_page_list(&b, FP_PORTAL_FR, nets, 3);
    assert(b.overflow && b.len < sizeof tiny);
}

static void step_pages(void)
{
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, page, sizeof page);
    fp_portal_page_network(&b, FP_PORTAL_FR, "Box \"<x>\"", false, 0);
    assert(!b.overflow);
    assert(strstr(page, "<h1>Box &quot;&lt;x&gt;&quot;</h1>"));
    assert(strstr(page, "name=\"ssid\" value=\"Box &quot;&lt;x&gt;&quot;\""));
    assert(strstr(page, "type=\"password\""));
    assert(strstr(page, "Afficher le mot de passe"));
    assert(strstr(page, "Autres réseaux"));
    assert(!strstr(page, "role=\"alert\""));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_portal_page_network(&b, FP_PORTAL_EN, "cafe", true, FP_PORTAL_SAVE_BAD_PASS);
    assert(!strstr(page, "type=\"password\"") && strstr(page, "This network is open"));
    assert(strstr(page, "8 to 63 characters"));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_portal_page_other(&b, FP_PORTAL_FR, FP_PORTAL_SAVE_BAD_SSID);
    assert(!b.overflow && strstr(page, "Nom du réseau") && strstr(page, "1 à 32"));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_portal_page_done(&b, FP_PORTAL_FR, "Livebox <7A2C>");
    assert(!b.overflow && strstr(page, "C’est enregistré"));
    assert(strstr(page, "Le cadre se connecte à Livebox &lt;7A2C&gt;."));
    assert(strstr(page, "affiche la suite"));
}

static void signal_cases(void)
{
    assert(strcmp(fp_portal_signal_words(FP_PORTAL_FR, -40), "Signal fort") == 0);
    assert(strcmp(fp_portal_signal_words(FP_PORTAL_FR, -60), "Signal fort") == 0);
    assert(strcmp(fp_portal_signal_words(FP_PORTAL_FR, -61), "Signal bon") == 0);
    assert(strcmp(fp_portal_signal_words(FP_PORTAL_FR, -80), "Signal moyen") == 0);
    assert(strcmp(fp_portal_signal_words(FP_PORTAL_EN, -81), "Weak signal") == 0);
}

int main(void)
{
    lang_cases();
    route_cases();
    param_cases();
    save_cases();
    list_cases();
    step_pages();
    signal_cases();
    printf("test_setup_portal: all cases passed\n");
    return 0;
}
