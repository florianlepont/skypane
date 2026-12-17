idf_component_register(
    SRC_DIRS "."
    INCLUDE_DIRS "."
    REQUIRES "nvs_flash" "esp_timer" "driver" "heap"
              "esp_wifi" "esp_netif" "esp_event" "esp_http_client" "esp-tls"
              "mbedtls" "json" "esp_app_format" "esp_hw_support" "esp_adc"
              "tcp_transport" "esp_https_ota" "app_update" "esp_partition" "esp_pm"
              "esp_http_server" "bootloader_support"
              "esp_driver_usb_serial_jtag"
    EMBED_FILES "portal_a320.webp" "portal_panel.webp"
)
