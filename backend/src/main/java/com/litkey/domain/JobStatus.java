package com.litkey.domain;

/** 잠금 작업 상태. */
public enum JobStatus {
    PENDING,  // 생성 중
    DONE,     // 완료 (키·잠긴 파일 준비됨)
    FAILED    // 실패
}
