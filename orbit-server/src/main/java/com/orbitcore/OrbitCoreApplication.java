package com.orbitcore;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * 星枢（OrbitCore）后端服务启动入口。
 * - @EnableScheduling：开启 Spring 定时任务支持，让 LeaseSweeper 可以按固定间隔巡检过期任务。
 * - @MapperScan：自动扫描 com.orbitcore.mapper 包下的 MyBatis 接口并注册为 Spring Bean。
 */
@SpringBootApplication
@EnableScheduling
@MapperScan("com.orbitcore.mapper")
public class OrbitCoreApplication {

    public static void main(String[] args) {
        SpringApplication.run(OrbitCoreApplication.class, args);
    }
}
