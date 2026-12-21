package com.litkey.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

/** 엔진 /unlock 응답 (평문 base64). */
public record EngineDataResponse(@JsonProperty("data_b64") String dataB64) {}
