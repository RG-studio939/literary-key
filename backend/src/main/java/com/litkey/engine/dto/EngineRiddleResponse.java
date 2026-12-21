package com.litkey.engine.dto;

import com.fasterxml.jackson.annotation.JsonProperty;

/** 엔진 /riddle 응답. */
public record EngineRiddleResponse(@JsonProperty("public") String publicSentence) {}
