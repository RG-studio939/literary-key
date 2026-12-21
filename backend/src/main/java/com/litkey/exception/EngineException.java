package com.litkey.exception;

/** 파이썬 엔진 호출 중 생긴 오류. 엔진이 돌려준 상태 코드를 그대로 전한다. */
public class EngineException extends RuntimeException {
    private final int status;

    public EngineException(int status, String message) {
        super(message);
        this.status = status;
    }

    public int getStatus() {
        return status;
    }
}
