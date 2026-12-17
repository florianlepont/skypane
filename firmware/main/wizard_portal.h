/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The pages the frame serves on its own access point when it is being set
 * up for the first time, before the getting-started wizard continues on
 * the Internet: Bienvenue, Votre Wi-Fi, Mot de passe, then the trial join
 * of the chosen network while the access point stays up (Connexion du
 * cadre…, then Le cadre est connecté with Continuer, or Mot de passe
 * refusé with Réessayer). French or English like the setup page
 * (setup_portal.h), in its look plus wizard_page.h. Pure C11, no ESP-IDF:
 * host-tested by firmware/tests/test_wizard_portal.c; wifi_setup.c feeds
 * it the scan and the join's state.
 *
 * Continuer carries the frame's welcome link, the companion origin and
 * the claim token from the secret partition. The token is written into
 * that one link only: never into a log line, the status answer, another
 * page or the panel. Network names are escaped as on the setup page. */
#pragma once

#include <stdbool.h>
#include <stddef.h>

#include "nvs_schema.h"
#include "setup_portal.h"

/* Parts of the wizard's step bar; the frame's pages are its first three. */
#define FP_WIZARD_STEPS 8

/* Room for origin + "/welcome?t=" + token + "&w=1" and the NUL. */
#define FP_WIZARD_URL_CAP \
    (FP_NVS_COMPANION_MAX + sizeof("/welcome?t=") + FP_NVS_CLAIM_LEN + \
     sizeof("&w=1") - 1)

typedef enum {
    FP_WIZARD_JOIN_NONE = 0,  /* no network chosen yet */
    FP_WIZARD_JOIN_TRYING,    /* the frame is joining it */
    FP_WIZARD_JOIN_JOINED,    /* joined: the password is right */
    FP_WIZARD_JOIN_REFUSED,   /* the network refused the frame */
    FP_WIZARD_JOIN_NOT_FOUND, /* the network did not answer */
} fp_wizard_join_t;

/* "none", "trying", "joined", "refused" or "not_found". */
const char *fp_wizard_join_token(fp_wizard_join_t s);

/* What a failed join's Wi-Fi reason code means for the person: the
 * no-network reasons (ESP-IDF 201 and 210 to 212) and no reason at all
 * read as not found, any other as refused. */
fp_wizard_join_t fp_wizard_join_from_reason(int reason);

/* Writes origin + "/welcome?t=" + token + "&w=1" into out; w=1 tells the
 * companion the wizard runs on the frame's own network, so its last
 * button comes back to the frame's /fin page. False, with out
 * emptied, when origin is not a companion origin, token not a claim
 * token (validate.h), or the link does not fit. */
bool fp_wizard_continue_url(char *out, size_t cap, const char *origin,
                            const char *token);

/* The landing page: the plane crossing a drawn frame, Bienvenue, one
 * line, Commencer to /wifi. */
void fp_wizard_page_welcome(fp_portal_buf_t *b, fp_portal_lang_t lang);

/* Step 1: networks in range (rows as fp_portal_page_list picks them) and
 * Autre réseau…; nets strongest first. */
void fp_wizard_page_wifi(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const fp_portal_net_t *nets, size_t n);

/* Step 2: the password of one network; err as fp_portal_page_network. */
void fp_wizard_page_password(fp_portal_buf_t *b, fp_portal_lang_t lang,
                             const char *ssid, bool open, int err);

/* Step 2 for a network typed by name. */
void fp_wizard_page_other(fp_portal_buf_t *b, fp_portal_lang_t lang, int err);

/* Step 3: the trial join of ssid in state s. continue_url (from
 * fp_wizard_continue_url) is the Continuer link once joined, opened on
 * the frame's shared network in the same window; with none,
 * the joined page has no button. FP_WIZARD_JOIN_NONE draws the waiting
 * page; the caller sends the list instead. */
void fp_wizard_page_join(fp_portal_buf_t *b, fp_portal_lang_t lang,
                         const char *ssid, fp_wizard_join_t s,
                         const char *continue_url);

/* The page the wizard ends on, served by the frame: C'est terminé and
 * one line. The frame stops its network right after. */
void fp_wizard_page_fin(fp_portal_buf_t *b, fp_portal_lang_t lang);

/* {"state":"<token>"} for /status. */
void fp_wizard_status_json(fp_portal_buf_t *b, fp_wizard_join_t s);
