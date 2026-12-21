package com.litkey.engine;

import com.litkey.engine.dto.EngineDataResponse;
import com.litkey.engine.dto.EngineLockResponse;
import com.litkey.engine.dto.EngineRiddleResponse;
import com.litkey.exception.EngineException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;

import java.util.HashMap;
import java.util.Map;

/**
 * 파이썬 엔진 서비스(암호·경로·키·AI 생성)를 호출한다.
 * 규칙 DB와 생성 프롬프트는 엔진 안에만 있고, 여기서는 결과만 받는다.
 */
@Component
public class EngineClient {

    private final WebClient web;

    public EngineClient(@Value("${engine.base-url}") String baseUrl, WebClient.Builder builder) {
        this.web = builder.baseUrl(baseUrl).build();
    }

    public EngineLockResponse lock(String dataB64, String mode) {
        Map<String, Object> body = new HashMap<>();
        body.put("data_b64", dataB64);
        body.put("mode", mode);        // null이면 엔진이 주사위로 고른다
        body.put("mock", false);
        return post("/lock", body, EngineLockResponse.class);
    }

    public String unlock(String lockedB64, String key) {
        Map<String, Object> body = new HashMap<>();
        body.put("locked_b64", lockedB64);
        body.put("key", key);
        return post("/unlock", body, EngineDataResponse.class).dataB64();
    }

    public String riddle(String lockedB64) {
        Map<String, Object> body = new HashMap<>();
        body.put("locked_b64", lockedB64);
        return post("/riddle", body, EngineRiddleResponse.class).publicSentence();
    }

    private <T> T post(String path, Object body, Class<T> type) {
        return web.post()
                .uri(path)
                .bodyValue(body)
                // 엔진이 4xx/5xx면 본문의 detail을 꺼내 EngineException으로 바꾼다
                .retrieve()
                .onStatus(s -> s.is4xxClientError() || s.is5xxServerError(), resp ->
                        resp.bodyToMono(Map.class).map(m -> {
                            Object detail = m == null ? null : m.get("detail");
                            return new EngineException(resp.statusCode().value(),
                                    detail != null ? detail.toString() : "엔진 오류");
                        }))
                .bodyToMono(type)
                .block();
    }
}
