package com.litkey.dto;

/** 잠금 요청을 받으면 작업 번호를 바로 돌려준다. */
public record JobCreatedResponse(Long jobId, String status) {}
