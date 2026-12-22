package com.orbitcore.common;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.MapperFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.databind.json.JsonMapper;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Map;
import java.util.TreeMap;

/**
 * 规范化 JSON 与 SHA-256 指纹工具类。
 * 用于计算 request_hash、step_payload_hash、finish_payload_hash，
 * 即使调用方传入的 JSON 字段顺序不同，排序后算出的摘要也完全一致。
 */
public final class HashUtils {

    // 开启按 key 字母序排序，保证同样内容的 JSON 序列化结果唯一
    private static final ObjectMapper CANONICAL_MAPPER = JsonMapper.builder()
            .configure(MapperFeature.SORT_PROPERTIES_ALPHABETICALLY, true)
            .configure(SerializationFeature.ORDER_MAP_ENTRIES_BY_KEYS, true)
            .build();

    private HashUtils() {
    }

    /**
     * 对一组业务字段按 key 排序并规范化序列化后，计算 64 位十六进制 SHA-256 摘要。
     */
    public static String sha256Canonical(Map<String, Object> fields) {
        try {
            TreeMap<String, Object> sorted = new TreeMap<>();
            for (Map.Entry<String, Object> entry : fields.entrySet()) {
                sorted.put(entry.getKey(), normalizeValue(entry.getValue()));
            }
            byte[] jsonBytes = CANONICAL_MAPPER.writeValueAsBytes(sorted);
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] hash = digest.digest(jsonBytes);
            return HexFormat.of().formatHex(hash);
        } catch (JsonProcessingException | NoSuchAlgorithmException e) {
            throw new IllegalStateException("Failed to compute canonical SHA-256 hash", e);
        }
    }

    // 把 JsonNode 转成标准 Java Map/List 结构，确保嵌套对象里的 key 也会被排序
    private static Object normalizeValue(Object value) throws JsonProcessingException {
        if (value instanceof JsonNode node) {
            return CANONICAL_MAPPER.treeToValue(node, Object.class);
        }
        return value;
    }

    public static String toJsonString(JsonNode node) {
        if (node == null || node.isNull()) {
            return null;
        }
        try {
            Object normalized = CANONICAL_MAPPER.treeToValue(node, Object.class);
            return CANONICAL_MAPPER.writeValueAsString(normalized);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("Failed to serialize JSON node", e);
        }
    }

    public static JsonNode parseJson(String raw) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        try {
            return CANONICAL_MAPPER.readTree(raw.getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            throw new IllegalStateException("Failed to parse JSON string", e);
        }
    }
}
