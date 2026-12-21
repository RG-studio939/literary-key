package com.litkey.dto;

/** 작업 상태 조회 응답. 키는 여기 담지 않는다 (result에서만 한 번). */
public record JobStatusResponse(
        Long jobId, String status, String publicSentence, double bits, String error) {}
