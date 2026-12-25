-- 星枢 OrbitCore V0.4：基于 Redis Hash + Lua 的原子令牌桶限流脚本
-- 设计要点（高频面试考点）：
-- 1. 原子性：读取余额、按时间差补充令牌、校验扣减、刷新过期时间在单次 Lua 脚本内完成，杜绝并发竞态超发。
-- 2. 权威时钟：使用 Redis 服务端 TIME，避免多实例 orbit-server 节点之间的本机时钟漂移。
-- 3. 内存治理：每次更新自动计算并设置动态 PEXPIRE，冷门 appId 空闲后自动回收，避免内存泄漏。
--
-- KEYS[1] : 限流桶 Key，例如 orbit:rl:submit:wonder-orbit-v02
-- ARGV[1] : capacity        令牌桶容量（正整数，允许的最大突发量）
-- ARGV[2] : refill_per_sec  每秒补充的令牌数（支持小数，如 2.0）
-- ARGV[3] : requested       本次请求消耗的令牌数（通常为 1）
--
-- 返回值：{ allowed (1=放行, 0=限流), remaining_tokens (向下取整), retry_after_ms (建议重试等待毫秒数) }

local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local requested = tonumber(ARGV[3])

-- 1. 获取 Redis 服务端当前毫秒时间戳（TIME 返回 {秒, 微秒}）
local now_parts = redis.call('TIME')
local now_ms = tonumber(now_parts[1]) * 1000 + math.floor(tonumber(now_parts[2]) / 1000)

-- 2. 读取当前桶状态；首次访问按满桶初始化
local bucket = redis.call('HMGET', key, 'tokens', 'last_refill_ms')
local tokens = tonumber(bucket[1])
local last_refill_ms = tonumber(bucket[2])

if tokens == nil or last_refill_ms == nil then
    tokens = capacity
    last_refill_ms = now_ms
end

-- 3. 按时间差匀速补充令牌（不超过桶容量）
local elapsed_ms = now_ms - last_refill_ms
if elapsed_ms < 0 then
    elapsed_ms = 0
end

if elapsed_ms > 0 and refill_rate > 0 then
    local added = (elapsed_ms / 1000.0) * refill_rate
    tokens = math.min(capacity, tokens + added)
    last_refill_ms = now_ms
end

-- 4. 判断并尝试扣减令牌
local allowed = 0
local retry_after_ms = 0

if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
else
    allowed = 0
    if refill_rate > 0 then
        local missing = requested - tokens
        retry_after_ms = math.ceil((missing / refill_rate) * 1000.0)
    else
        retry_after_ms = 60000
    end
end

-- 5. 写回状态并刷新动态 TTL（至少 60 秒，或完整回满桶所需时间的 2 倍）
local ttl_ms = 60000
if refill_rate > 0 then
    local full_refill_ms = math.ceil((capacity / refill_rate) * 1000.0)
    ttl_ms = math.max(60000, full_refill_ms * 2)
end

redis.call('HSET', key,
    'tokens', string.format('%.6f', tokens),
    'last_refill_ms', tostring(last_refill_ms))
redis.call('PEXPIRE', key, ttl_ms)

return { allowed, math.floor(tokens), retry_after_ms }
