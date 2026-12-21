package com.litkey.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.Map;

/** 엔진 /lock 응답. */
public record EngineLockResponse(
        @JsonProperty("locked_b64") String lockedB64,
        String key,
        @JsonProperty("public") String publicSentence,
        double bits,
        String status,
        Map<String, Object> usage
) {}
