/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* Host-side unit test for the first-setup pages the frame serves
 * (firmware/main/wizard_portal.c): the Continuer link and its checks, the
 * reading of a failed join's reason, the status answer, and every page in
 * both languages with hostile network names; the claim token appears in
 * the joined page's link and nowhere else.
 * HOST_TEST_DEPS: setup_portal.c creds.c validate.c */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/setup_portal.h"
#include "../main/wizard_portal.h"

static char page[FP_PORTAL_PAGE_CAP];

#define TOKEN  "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
#define ORIGIN "https://frame.example.test"

static size_t count(const char *hay, const char *needle)
{
    size_t n = 0;
    for (const char *p = strstr(hay, needle); p; p = strstr(p + 1, needle)) {
        n++;
    }
    return n;
}

static void url_cases(void)
{
    char url[FP_WIZARD_URL_CAP];
    assert(fp_wizard_continue_url(url, sizeof url, ORIGIN, TOKEN));
    assert(strcmp(url, ORIGIN "/welcome?t=" TOKEN "&w=1") == 0);
    assert(fp_wizard_continue_url(url, sizeof url, "https://h.test:8443", TOKEN));
    assert(strcmp(url, "https://h.test:8443/welcome?t=" TOKEN "&w=1") == 0);

    /* The longest origin the secret partition holds still fits. */
    char longest[FP_NVS_COMPANION_MAX + 1] = "https://";
    memset(longest + 8, 'a', FP_NVS_COMPANION_MAX - 8);
    longest[FP_NVS_COMPANION_MAX] = 0;
    assert(fp_wizard_continue_url(url, sizeof url, longest, TOKEN));
    assert(strlen(url) == sizeof url - 1);

    const char *bad_origins[] = {
        NULL, "", "http://frame.example.test", "https://a.test/path",
        "https://a.test\"><script>", "javascript:alert(1)",
    };
    for (size_t i = 0; i < sizeof bad_origins / sizeof bad_origins[0]; i++) {
        assert(!fp_wizard_continue_url(url, sizeof url, bad_origins[i], TOKEN));
        assert(url[0] == 0);
    }
    const char *bad_tokens[] = {NULL, "", "abcdefghijklmnopqrstuvwxyz", TOKEN "A",
                                "ABCDEFGHIJKLMNOPQRSTUVWXY1"};
    for (size_t i = 0; i < sizeof bad_tokens / sizeof bad_tokens[0]; i++) {
        assert(!fp_wizard_continue_url(url, sizeof url, ORIGIN, bad_tokens[i]));
        assert(url[0] == 0);
    }
    char small[20];
    assert(!fp_wizard_continue_url(small, sizeof small, ORIGIN, TOKEN));
    assert(small[0] == 0);
    assert(!fp_wizard_continue_url(NULL, 0, ORIGIN, TOKEN));
}

static void reason_cases(void)
{
    assert(fp_wizard_join_from_reason(0) == FP_WIZARD_JOIN_NOT_FOUND);
    assert(fp_wizard_join_from_reason(201) == FP_WIZARD_JOIN_NOT_FOUND);
    assert(fp_wizard_join_from_reason(210) == FP_WIZARD_JOIN_NOT_FOUND);
    assert(fp_wizard_join_from_reason(212) == FP_WIZARD_JOIN_NOT_FOUND);
    assert(fp_wizard_join_from_reason(15) == FP_WIZARD_JOIN_REFUSED);  /* 4-way handshake */
    assert(fp_wizard_join_from_reason(202) == FP_WIZARD_JOIN_REFUSED); /* auth fail */
    assert(fp_wizard_join_from_reason(204) == FP_WIZARD_JOIN_REFUSED); /* handshake timeout */
    assert(fp_wizard_join_from_reason(2) == FP_WIZARD_JOIN_REFUSED);

    const char *tokens[] = {"none", "trying", "joined", "refused", "not_found"};
    fp_portal_buf_t b;
    for (int s = FP_WIZARD_JOIN_NONE; s <= FP_WIZARD_JOIN_NOT_FOUND; s++) {
        assert(strcmp(fp_wizard_join_token((fp_wizard_join_t)s), tokens[s]) == 0);
        char want[40];
        snprintf(want, sizeof want, "{\"state\":\"%s\"}", tokens[s]);
        fp_portal_buf_init(&b, page, sizeof page);
        fp_wizard_status_json(&b, (fp_wizard_join_t)s);
        assert(strcmp(page, want) == 0);
    }
}

static void welcome_cases(void)
{
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_welcome(&b, FP_PORTAL_FR);
    assert(!b.overflow && strstr(page, "<!DOCTYPE html>") == page);
    assert(strstr(page, "<h1>Bienvenue</h1>"));
    assert(strstr(page, "Votre cadre va montrer l’avion qui décolle ou atterrit près de chez vous."));
    assert(strstr(page, "href=\"/wifi\">Commencer</a>"));
    assert(strstr(page, "src=\"/a320.webp\""));
    assert(strstr(page, "prefers-reduced-motion"));
    assert(!strstr(page, "class=\"steps\"")); /* no step bar on the landing */

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_welcome(&b, FP_PORTAL_EN);
    assert(!b.overflow && strstr(page, "lang=\"en\"") && strstr(page, ">Start</a>"));
}

static void wifi_cases(void)
{
    fp_portal_net_t nets[20] = {
        {"Maison", -50, false},
        {"<img src=x onerror=alert(1)>", -70, false},
        {"Maison", -80, false},
        {"", -40, false},
        {"Café & co", -88, true},
    };
    char names[15][12];
    for (int i = 5; i < 20; i++) {
        snprintf(names[i - 5], sizeof names[0], "Voisin-%d", i);
        nets[i].ssid = names[i - 5];
        nets[i].rssi = -90;
    }
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_wifi(&b, FP_PORTAL_FR, nets, 20);
    assert(!b.overflow);
    assert(strstr(page, "<h1>Votre Wi-Fi</h1>"));
    assert(strstr(page, "Celui de la pièce où sera le cadre."));
    assert(strstr(page, "Étape 1 sur 8"));
    assert(count(page, "<span class=\"on\">") == 1 && count(page, "<span></span>") == 7);
    assert(strstr(page, "class=\"back\" href=\"/\""));
    assert(count(page, ">Maison<") == 1);
    assert(!strstr(page, "<img src=x"));
    assert(strstr(page, "&lt;img src=x onerror=alert(1)&gt;"));
    assert(count(page, "href=\"/net?s=") == FP_PORTAL_MAX_ROWS);
    assert(strstr(page, "Café &amp; co"));
    assert(strstr(page, "/net?s=Caf%C3%A9%20%26%20co&amp;o=1\""));
    assert(strstr(page, "Signal faible, ouvert"));
    /* A lock on each secured row, none on the open one or Autre réseau. */
    assert(count(page, "class=\"lock\"") == FP_PORTAL_MAX_ROWS - 1);
    assert(strstr(page, "href=\"/other\""));
    assert(strstr(page, "Autre réseau…"));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_wifi(&b, FP_PORTAL_EN, NULL, 0);
    assert(!b.overflow && strstr(page, "Step 1 of 8") && strstr(page, "Other network…"));
}

static void password_cases(void)
{
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_password(&b, FP_PORTAL_FR, "Box \"<x>\"", false, 0);
    assert(!b.overflow);
    assert(strstr(page, "<h1>Mot de passe</h1>"));
    assert(strstr(page, "Du réseau « Box &quot;&lt;x&gt;&quot; »."));
    assert(strstr(page, "name=\"ssid\" value=\"Box &quot;&lt;x&gt;&quot;\""));
    assert(strstr(page, "type=\"password\""));
    assert(strstr(page, ">Connecter le cadre</button>"));
    assert(strstr(page, "Étape 2 sur 8") && strstr(page, "href=\"/wifi\""));
    assert(!strstr(page, "role=\"alert\""));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_password(&b, FP_PORTAL_EN, "cafe", true, FP_PORTAL_SAVE_BAD_PASS);
    assert(!strstr(page, "type=\"password\"") && strstr(page, "This network is open"));
    assert(strstr(page, "8 to 63 characters") && strstr(page, "Connect the frame"));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_other(&b, FP_PORTAL_FR, FP_PORTAL_SAVE_BAD_SSID);
    assert(!b.overflow && strstr(page, "<h1>Autre réseau</h1>") && strstr(page, "1 à 32"));
    assert(strstr(page, "name=\"ssid\"") && strstr(page, "name=\"pass\""));
}

static void join_cases(void)
{
    char url[FP_WIZARD_URL_CAP];
    assert(fp_wizard_continue_url(url, sizeof url, ORIGIN, TOKEN));
    const char *ssid = "Box <&> \"x\"";
    fp_portal_buf_t b;

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_join(&b, FP_PORTAL_FR, ssid, FP_WIZARD_JOIN_TRYING, url);
    assert(!b.overflow);
    assert(strstr(page, "<h1>Connexion du cadre…</h1>"));
    assert(strstr(page, "Au réseau « Box &lt;&amp;&gt; &quot;x&quot; ». Quelques secondes."));
    assert(strstr(page, "fetch('/status'") && strstr(page, "http-equiv=\"refresh\""));
    assert(strstr(page, "Étape 3 sur 8"));
    assert(strstr(page, "href=\"/net?s=Box%20%3C%26%3E%20%22x%22\""));
    assert(!strstr(page, TOKEN));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_join(&b, FP_PORTAL_FR, ssid, FP_WIZARD_JOIN_JOINED, url);
    assert(!b.overflow);
    assert(strstr(page, "<h1>Le cadre est connecté</h1>"));
    assert(strstr(page, "Sur le réseau « Box &lt;&amp;&gt; &quot;x&quot; »."));
    assert(strstr(page, "id=\"go\" href=\"" ORIGIN "/welcome?t=" TOKEN "&amp;w=1\">Continuer</a>"));
    assert(count(page, TOKEN) == 1);
    /* A plain link: the wizard opens in the same window, on the frame's
     * shared network. */
    assert(!strstr(page, "<script>") && !strstr(page, "<img"));
    assert(!strstr(page, "class=\"back\"")); /* no way back once joined */
    assert(!strstr(page, "http-equiv"));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_join(&b, FP_PORTAL_FR, ssid, FP_WIZARD_JOIN_JOINED, NULL);
    assert(!b.overflow && !strstr(page, "id=\"go\"") && !strstr(page, "<script>"));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_join(&b, FP_PORTAL_FR, ssid, FP_WIZARD_JOIN_REFUSED, url);
    assert(!b.overflow && strstr(page, "<h1>Mot de passe refusé</h1>"));
    assert(strstr(page, "Vérifiez-le et réessayez."));
    assert(count(page, "href=\"/net?s=Box%20%3C%26%3E%20%22x%22\"") == 2); /* Back, Réessayer */
    assert(strstr(page, ">Réessayer</a>"));
    assert(!strstr(page, TOKEN) && !strstr(page, "fetch("));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_join(&b, FP_PORTAL_EN, "home", FP_WIZARD_JOIN_NOT_FOUND, url);
    assert(!b.overflow && strstr(page, "<h1>Network not found</h1>"));
    assert(strstr(page, ">Try again</a>") && !strstr(page, TOKEN));

    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_join(&b, FP_PORTAL_EN, NULL, FP_WIZARD_JOIN_NONE, url);
    assert(!b.overflow && strstr(page, "Connecting the frame…") && !strstr(page, TOKEN));
}

static void fin_cases(void)
{
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_fin(&b, FP_PORTAL_FR);
    assert(!b.overflow && strstr(page, "<h1>C’est terminé</h1>"));
    assert(strstr(page, "Votre première image arrive sur le cadre."));
    assert(!strstr(page, "class=\"steps\"") && !strstr(page, "<a class=\"btn\""));
    assert(!strstr(page, "<script>"));
    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_fin(&b, FP_PORTAL_EN);
    assert(!b.overflow && strstr(page, "<h1>All done</h1>") && strstr(page, "lang=\"en\""));
}

/* The longest list a scan can give, twelve 32-character names that all
 * need escaping, fits the buffer the frame builds pages in, in both the
 * first-setup list and the plain list. */
static void longest_list_cases(void)
{
    fp_portal_net_t nets[FP_PORTAL_MAX_ROWS];
    char names[FP_PORTAL_MAX_ROWS][33];
    for (int i = 0; i < FP_PORTAL_MAX_ROWS; i++) {
        memset(names[i], '"', 32);
        names[i][30] = (char)('A' + i);
        names[i][32] = 0;
        nets[i].ssid = names[i];
        nets[i].rssi = -50;
        nets[i].open = false;
    }
    fp_portal_buf_t b;
    fp_portal_buf_init(&b, page, sizeof page);
    fp_wizard_page_wifi(&b, FP_PORTAL_FR, nets, FP_PORTAL_MAX_ROWS);
    assert(!b.overflow && strstr(page, "</html>"));
    fp_portal_buf_init(&b, page, sizeof page);
    fp_portal_page_list(&b, FP_PORTAL_FR, nets, FP_PORTAL_MAX_ROWS);
    assert(!b.overflow && strstr(page, "</html>"));
}

int main(void)
{
    url_cases();
    reason_cases();
    welcome_cases();
    wifi_cases();
    longest_list_cases();
    fin_cases();
    password_cases();
    join_cases();
    printf("test_wizard_portal: all cases passed\n");
    return 0;
}
