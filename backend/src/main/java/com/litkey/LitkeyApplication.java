package com.litkey;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableAsync;

@SpringBootApplication
@EnableAsync   // 생성이 ~1분이라 비동기 작업으로 처리
public class LitkeyApplication {
    public static void main(String[] args) {
        SpringApplication.run(LitkeyApplication.class, args);
    }
}
