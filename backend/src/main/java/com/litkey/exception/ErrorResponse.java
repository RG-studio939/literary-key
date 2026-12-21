package com.litkey.exception;

/** 오류 응답 공통 형식. */
public record ErrorResponse(int status, String error) {
}
