DO $$ 
BEGIN 
    -- 添加 post_id 列
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='model_outputs' AND column_name='post_id') THEN
        ALTER TABLE public.model_outputs ADD COLUMN post_id text;
    END IF;

    -- 添加 author_id 列（跨平台关联与溯源必需）
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='model_outputs' AND column_name='author_id') THEN
        ALTER TABLE public.model_outputs ADD COLUMN author_id text;
    END IF;

    -- 添加 parent_id 列
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='model_outputs' AND column_name='parent_id') THEN
        ALTER TABLE public.model_outputs ADD COLUMN parent_id text;
    END IF;

    -- 添加 style_vector 列
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='model_outputs' AND column_name='style_vector') THEN
        ALTER TABLE public.model_outputs ADD COLUMN style_vector float4[];
    END IF;

    -- 添加风险与传播分值字段 (阶段三计算结果)
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='model_outputs' AND column_name='risk_score') THEN
        ALTER TABLE public.model_outputs ADD COLUMN risk_score float8;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='model_outputs' AND column_name='spread_score') THEN
        ALTER TABLE public.model_outputs ADD COLUMN spread_score float8;
    END IF;
END $$;

-- author_id 会被关联簇查询用 in(...) 过滤，建索引避免大表超时
CREATE INDEX IF NOT EXISTS idx_model_outputs_author_id ON public.model_outputs (author_id);

-- 4. 新建跨平台关联簇表
CREATE TABLE IF NOT EXISTS public.user_associations (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    cluster_id text,
    author_id text,
    platform text,
    confidence float8,
    created_at timestamptz DEFAULT now()
);
-- 添加注释
COMMENT ON COLUMN public.model_outputs.risk_score IS 'CRI 网暴风险指数';
COMMENT ON COLUMN public.model_outputs.spread_score IS 'PR 传播潜力分值';
COMMENT ON TABLE public.user_associations IS '跨平台匿名用户关联簇存储表';
-- 5. 启用 RLS 并设置安全策略
ALTER TABLE public.user_associations ENABLE ROW LEVEL SECURITY;

-- 策略 1: 允许匿名用户(前端看板)只读访问
CREATE POLICY "Enable read access for all users" ON public.user_associations
    FOR SELECT USING (true);

-- 策略 2: 仅允许服务角色(后端脚本)进行增删改
-- 注意：Service Role Key 默认绕过 RLS，但显式声明策略是个好习惯
CREATE POLICY "Enable insert for service role only" ON public.user_associations
    FOR INSERT WITH CHECK (auth.role() = 'service_role');

CREATE POLICY "Enable update for service role only" ON public.user_associations
    FOR UPDATE USING (auth.role() = 'service_role');

CREATE POLICY "Enable delete for service role only" ON public.user_associations
    FOR DELETE USING (auth.role() = 'service_role');
