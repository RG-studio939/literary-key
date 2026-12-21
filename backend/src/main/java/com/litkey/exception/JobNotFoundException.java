package com.litkey.exception;

/** 작업 번호로 작업을 찾지 못함 → 404 */
public class JobNotFoundException extends RuntimeException {
    public JobNotFoundException(Long id) {
        super("작업을 찾을 수 없어요: " + id);
    }
}
