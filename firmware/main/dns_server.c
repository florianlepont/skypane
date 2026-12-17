/*
 * SPDX-FileCopyrightText: 2021-2023 Espressif Systems (Shanghai) CO LTD
 *
 * SPDX-License-Identifier: Unlicense OR CC0-1.0
 *
 * Vendored from ESP-IDF v5.3.1 examples/protocols/http_server/captive_portal/
 * components/dns_server/dns_server.c; the changes are listed in
 * firmware/VENDOR.md.
 */

#include <sys/param.h>
#include <inttypes.h>
#include <string.h>

#include "esp_log.h"
#include "esp_system.h"
#include "esp_check.h"
#include "esp_netif.h"

#include "lwip/err.h"
#include "lwip/sockets.h"
#include "lwip/sys.h"
#include "lwip/netdb.h"
#include "dns_server.h"
#include "dns_reply.h"

#define DNS_PORT (53)
#define DNS_MAX_LEN (384)

#define RX_LEN (300)
/* The largest answer relayed: an Ethernet-sized datagram. */
#define RELAY_LEN (1500)
/* How long the relay waits for the upstream server's answer. */
#define RELAY_WAIT_MS (1500)

static const char *TAG = "fp_dns";

// DNS server handle
struct dns_server_handle {
    bool started;
    TaskHandle_t task;
    /* Once set (network byte order), every query is passed to this
     * server and its answer handed back, instead of the wildcard answer. */
    volatile uint32_t upstream;
    int up_sock;
    uint8_t relay_buf[RELAY_LEN];
    int num_of_entries;
    dns_entry_pair_t entry[];
};

/* Address for name from the configured rules, network byte order; 0 when
 * no rule applies. */
static uint32_t lookup_rule(const char *name, void *ctx)
{
    dns_server_handle_t h = ctx;
    for (int i = 0; i < h->num_of_entries; ++i) {
        if (strcmp(h->entry[i].name, "*") != 0 && strcmp(h->entry[i].name, name) != 0) {
            continue;
        }
        if (h->entry[i].if_key) {
            esp_netif_ip_info_t ip_info;
            esp_netif_get_ip_info(esp_netif_get_handle_from_ifkey(h->entry[i].if_key), &ip_info);
            return ip_info.ip.addr;
        }
        if (h->entry[i].ip.addr != IPADDR_ANY) {
            return h->entry[i].ip.addr;
        }
    }
    return 0;
}

/* One line per question during a setup window: which names a phone checks
 * and with which record types is the first thing to read when a phone does
 * not open the setup page by itself. Names only, never a payload. */
static void note_question(const char *name, uint16_t qtype, void *ctx)
{
    (void)ctx;
    ESP_LOGI(TAG, "dns q %.64s t=%u", name, (unsigned)qtype);
}


/* Passes one query to the upstream server and waits for the answer that
 * carries the same id. Returns its length in h->relay_buf, or -1. */
static int relay_query(dns_server_handle_t h, const char *query, int len)
{
    if (len < 2) {
        return -1;
    }
    if (h->up_sock < 0) {
        h->up_sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
        if (h->up_sock < 0) {
            return -1;
        }
        struct timeval tv = { .tv_sec = RELAY_WAIT_MS / 1000,
                               .tv_usec = (RELAY_WAIT_MS % 1000) * 1000 };
        setsockopt(h->up_sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    }
    struct sockaddr_in up = { .sin_family = AF_INET, .sin_port = htons(DNS_PORT) };
    up.sin_addr.s_addr = h->upstream;
    if (sendto(h->up_sock, query, len, 0, (struct sockaddr *)&up, sizeof(up)) < 0) {
        return -1;
    }
    for (;;) {
        int n = recvfrom(h->up_sock, h->relay_buf, sizeof(h->relay_buf), 0, NULL, NULL);
        if (n < 0) {
            return -1; /* timed out: the phone asks again */
        }
        if (n >= 2 && h->relay_buf[0] == (uint8_t)query[0] &&
            h->relay_buf[1] == (uint8_t)query[1]) {
            return n;
        }
    }
}

void dns_server_set_upstream(dns_server_handle_t h, uint32_t addr)
{
    if (h) {
        h->upstream = addr;
    }
}

/*
    Sets up a socket and listen for DNS queries,
    replies to all type A queries with the IP of the softAP
*/
void dns_server_task(void *pvParameters)
{
    char rx_buffer[RX_LEN];
    char addr_str[128];
    int addr_family;
    int ip_protocol;
    dns_server_handle_t handle = pvParameters;

    while (handle->started) {

        struct sockaddr_in dest_addr;
        dest_addr.sin_addr.s_addr = htonl(INADDR_ANY);
        dest_addr.sin_family = AF_INET;
        dest_addr.sin_port = htons(DNS_PORT);
        addr_family = AF_INET;
        ip_protocol = IPPROTO_IP;
        inet_ntoa_r(dest_addr.sin_addr, addr_str, sizeof(addr_str) - 1);

        int sock = socket(addr_family, SOCK_DGRAM, ip_protocol);
        if (sock < 0) {
            ESP_LOGE(TAG, "Unable to create socket: errno %d", errno);
            break;
        }
        ESP_LOGD(TAG, "Socket created");

        int err = bind(sock, (struct sockaddr *)&dest_addr, sizeof(dest_addr));
        if (err < 0) {
            ESP_LOGE(TAG, "Socket unable to bind: errno %d", errno);
        }
        ESP_LOGD(TAG, "Socket bound, port %d", DNS_PORT);

        while (handle->started) {
            ESP_LOGD(TAG, "Waiting for data");
            struct sockaddr_in6 source_addr; // Large enough for both IPv4 or IPv6
            socklen_t socklen = sizeof(source_addr);
            int len = recvfrom(sock, rx_buffer, sizeof(rx_buffer) - 1, 0, (struct sockaddr *)&source_addr, &socklen);

            // Error occurred during receiving
            if (len < 0) {
                ESP_LOGE(TAG, "recvfrom failed: errno %d", errno);
                close(sock);
                break;
            }
            // Data received
            else {
                // Get the sender's ip address as string
                if (source_addr.sin6_family == PF_INET) {
                    inet_ntoa_r(((struct sockaddr_in *)&source_addr)->sin_addr.s_addr, addr_str, sizeof(addr_str) - 1);
                } else if (source_addr.sin6_family == PF_INET6) {
                    inet6_ntoa_r(source_addr.sin6_addr, addr_str, sizeof(addr_str) - 1);
                }

                // Null-terminate whatever we received and treat like a string...
                rx_buffer[len] = 0;

                uint8_t reply_buf[DNS_MAX_LEN];
                const uint8_t *reply = reply_buf;
                int reply_len;
                if (handle->upstream) {
                    reply_len = relay_query(handle, rx_buffer, len);
                    reply = handle->relay_buf;
                } else {
                    reply_len = fp_dns_reply((const uint8_t *)rx_buffer, (size_t)len, reply_buf,
                                             sizeof(reply_buf), lookup_rule, note_question, handle);
                }

                ESP_LOGD(TAG, "Received %d bytes from %s | DNS reply with len: %d", len, addr_str, reply_len);
                if (reply_len <= 0) {
                    ESP_LOGD(TAG, "Failed to prepare a DNS reply");
                } else {
                    int err = sendto(sock, reply, reply_len, 0, (struct sockaddr *)&source_addr, sizeof(source_addr));
                    if (err < 0) {
                        ESP_LOGE(TAG, "Error occurred during sending: errno %d", errno);
                        break;
                    }
                }
            }
        }

        if (sock != -1) {
            ESP_LOGE(TAG, "Shutting down socket");
            shutdown(sock, 0);
            close(sock);
        }
    }
    vTaskDelete(NULL);
}

dns_server_handle_t start_dns_server(dns_server_config_t *config)
{
    dns_server_handle_t handle = calloc(1, sizeof(struct dns_server_handle) + config->num_of_entries * sizeof(dns_entry_pair_t));
    ESP_RETURN_ON_FALSE(handle, NULL, TAG, "Failed to allocate dns server handle");

    handle->started = true;
    handle->up_sock = -1;
    handle->num_of_entries = config->num_of_entries;
    memcpy(handle->entry, config->item, config->num_of_entries * sizeof(dns_entry_pair_t));

    xTaskCreate(dns_server_task, "dns_server", 4096, handle, 5, &handle->task);
    return handle;
}

void stop_dns_server(dns_server_handle_t handle)
{
    if (handle) {
        handle->started = false;
        vTaskDelete(handle->task);
        if (handle->up_sock >= 0) {
            close(handle->up_sock);
        }
        free(handle);
    }
}
