package com.litkey.dto;

/** 완료된 작업의 결과. key 와 잠긴 파일은 '한 번만' 내려준다. */
public record ResultResponse(
        String status, String key, String lockedB64, String publicSentence) {}
