idf_component_register(SRCS "main.c"
    PRIV_REQUIRES app_display app_net app_pendant esp-mosaico-bsp esp_timer esp_iris esp_mosaico_app_recovery
        esp_mosaico_gsp_bundle esp_mosaico_gsp_iris nvs_flash log)
