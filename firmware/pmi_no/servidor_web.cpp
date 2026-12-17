// =============================================================================
// servidor_web.cpp — ver servidor_web.h
// =============================================================================
#include <Arduino.h>
#include <WiFi.h>
#include "esp_http_server.h"
#include "servidor_web.h"
#include "config.h"
#include "estado.h"

extern uint8_t cpu_uso_pct;                       // calculado pelo supervisor (pmi_no.ino)

// Página: HTML + JavaScript pequenos (cabem na flash, sem biblioteca externa)
static const char PAGINA[] = R"HTML(<!doctype html><html lang="pt-br"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Nó PMI</title>
<style>body{font-family:sans-serif;margin:12px;background:#fff;color:#222}canvas{width:100%;height:260px;border:1px solid #ccc}
td{padding:2px 8px}</style></head><body><h3>Nó PMI — sinal da planta (filtrado)</h3>
<canvas id="c" width="800" height="260"></canvas><div id="esc"></div>
<table id="t"></table>
<p>Hampel <select id="h"><option>0</option><option selected>5</option><option>7</option></select>
passa-baixa (Hz) <input id="pb" value="2" size="3">
método <select id="s"><option value="0">Butterworth 2ª</option><option value="1">Butterworth 4ª</option>
<option value="2">média exponencial</option><option value="3">média móvel 4</option><option value="4">média móvel 8</option>
<option value="5">FIR 21</option></select> <button onclick="muda()">aplicar</button></p>
<script>
const c=document.getElementById('c'),x=c.getContext('2d');
async function dados(){const r=await(await fetch('/api/dados')).json();const v=r.nv;if(!v.length)return;
let mn=Math.min(...v),mx=Math.max(...v);if(mx-mn<1000){mx+=500;mn-=500}
x.clearRect(0,0,800,260);x.beginPath();v.forEach((y,i)=>{const px=i*800/(v.length-1),py=250-(y-mn)*240/(mx-mn);i?x.lineTo(px,py):x.moveTo(px,py)});
x.strokeStyle='#1f6fb4';x.stroke();document.getElementById('esc').textContent='faixa: '+((mx-mn)/1000).toFixed(2)+' µV em 10 s'}
async function estado(){const r=await(await fetch('/api/estado')).json();
document.getElementById('t').innerHTML=Object.entries(r).map(([k,v])=>'<tr><td>'+k+'</td><td>'+v+'</td></tr>').join('')}
function muda(){fetch('/api/filtro?hampel='+h.value+'&pb='+pb.value+'&suave='+s.value)}
setInterval(dados,1000);setInterval(estado,2000);dados();estado();
</script></body></html>)HTML";

char buf_web[WEB_PONTOS * 13 + 128];              // resposta JSON (o servidor atende um pedido por vez)
#define buf buf_web            // resposta JSON (o servidor atende um pedido por vez)

static esp_err_t rota_pagina(httpd_req_t *req)
{
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_send(req, PAGINA, HTTPD_RESP_USE_STRLEN);
}

// Monta o JSON com as últimas amostras. Separado da rota para o teste de
// estresse poder chamá-lo sem Wi-Fi (simula alguém olhando a página).
int web_monta_dados(char *buf, size_t tam)
{
    static int32_t copia[WEB_PONTOS];
    uint32_t total;
    portENTER_CRITICAL(&g.trava_web);              // seção crítica: só copia (poucos µs)
    total = g.web_n;
    memcpy(copia, g.web_buf, sizeof copia);
    portEXIT_CRITICAL(&g.trava_web);
    uint32_t n = total < WEB_PONTOS ? total : WEB_PONTOS;
    int p = snprintf(buf, tam, "{\"n\":%lu,\"fs\":%d,\"nv\":[", (unsigned long)total, ADS_FS_SPS);
    for (uint32_t i = 0; i < n; i++) {             // da mais antiga para a mais nova
        uint32_t k = (total - n + i) % WEB_PONTOS;
        int64_t nv = (int64_t)copia[k] * NV_POR_CODIGO_X1000 / 1000;   // código → nV na planta
        p += snprintf(buf + p, tam - p, "%s%lld", i ? "," : "", (long long)nv);
    }
    p += snprintf(buf + p, tam - p, "]}");
    return p;
}

static esp_err_t rota_dados(httpd_req_t *req)
{
    int p = web_monta_dados(buf, sizeof buf);
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, buf, p);
}

static esp_err_t rota_estado(httpd_req_t *req)
{
    int p = snprintf(buf, sizeof buf,
        "{\"tempo_s\":%lu,\"amostras\":%lu,\"perdidas\":%lu,\"erros_crc\":%lu,\"erros_i2c\":%lu,"
        "\"fila_max\":%lu,\"fila_cheia\":%lu,\"impulsos\":%lu,\"lora_pacotes\":%lu,"
        "\"cpu_pct\":%u,\"bateria_mv\":%u,\"soc_pct\":%u,\"carregando\":%s,"
        "\"hampel\":%u,\"pb_hz\":%.2f,\"metodo\":%u,\"memoria_livre\":%lu}",
        (unsigned long)(millis() / 1000), (unsigned long)g.c.amostras, (unsigned long)g.c.perdidas,
        (unsigned long)g.c.erros_crc, (unsigned long)g.c.erros_i2c, (unsigned long)g.c.fila_max,
        (unsigned long)g.c.fila_cheia, (unsigned long)g.c.impulsos, (unsigned long)g.c.lora_pacotes,
        cpu_uso_pct, g.bat.mv, g.bat.soc, g.bat.carregando ? "true" : "false",
        g.cfg_pedida.hampel_n, (double)g.cfg_pedida.fc_pb, g.cfg_pedida.suave,
        (unsigned long)ESP.getFreeHeap());
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, buf, p);
}

static esp_err_t rota_filtro(httpd_req_t *req)
{
    char q[96], v[16];
    filtros_config_t c = g.cfg_pedida;              // parte da configuração atual
    if (httpd_req_get_url_query_str(req, q, sizeof q) == ESP_OK) {
        if (httpd_query_key_value(q, "hampel", v, sizeof v) == ESP_OK) {
            int h = atoi(v);
            c.hampel_n = (h == 5 || h == 7) ? h : 0;
        }
        if (httpd_query_key_value(q, "pb", v, sizeof v) == ESP_OK) {
            float f = atof(v);
            c.fc_pb = (f >= 0 && f < 9.5f) ? f : c.fc_pb;   // abaixo de Nyquist (10 Hz)
        }
        if (httpd_query_key_value(q, "suave", v, sizeof v) == ESP_OK) {
            int s = atoi(v);
            if (s >= SUAVE_BW2 && s <= SUAVE_FIR21) c.suave = s;
        }
    }
    g.cfg_pedida = c;                               // a tarefa do ADC aplica entre duas amostras
    g.cfg_versao++;
    return rota_estado(req);
}

bool servidor_inicia()
{
#if !USAR_WIFI
    return false;
#else
    WiFi.mode(WIFI_AP);
    if (!WiFi.softAP(WIFI_SSID, WIFI_SENHA)) return false;    // cria a rede PMI-no (192.168.4.1)
    httpd_handle_t srv = NULL;
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.task_priority = PRIO_WEB;                  // abaixo do ADC e do envio
    cfg.stack_size = 5120;
    cfg.max_open_sockets = 3;                      // poucos clientes ao mesmo tempo: menos memória
    cfg.lru_purge_enable = true;                   // fecha a conexão mais velha se faltar lugar
    if (httpd_start(&srv, &cfg) != ESP_OK) return false;
    httpd_uri_t r1 = {"/", HTTP_GET, rota_pagina, NULL};
    httpd_uri_t r2 = {"/api/dados", HTTP_GET, rota_dados, NULL};
    httpd_uri_t r3 = {"/api/estado", HTTP_GET, rota_estado, NULL};
    httpd_uri_t r4 = {"/api/filtro", HTTP_GET, rota_filtro, NULL};
    httpd_register_uri_handler(srv, &r1);
    httpd_register_uri_handler(srv, &r2);
    httpd_register_uri_handler(srv, &r3);
    httpd_register_uri_handler(srv, &r4);
    return true;
#endif
}
