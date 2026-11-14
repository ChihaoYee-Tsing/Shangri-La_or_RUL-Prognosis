package cn.iocoder.yudao.module.phm.service.rul.model;

/** Shared boundary validation. Never silently truncate or repair invalid time axes. */
public final class RulValidation {
    private RulValidation() {}
    public static void series(RulModel.AlgoSeries s) {
        if(s==null || s.getTime()==null || s.getValue()==null || s.getTime().length<2
                || s.getTime().length!=s.getValue().length)
            throw new IllegalArgumentException("退化序列须等长且至少2点");
        for(int i=0;i<s.getTime().length;i++) {
            if(!Double.isFinite(s.getTime()[i]) || s.getTime()[i]<0 || !Double.isFinite(s.getValue()[i])
                    || (i>0 && s.getTime()[i]<=s.getTime()[i-1]))
                throw new IllegalArgumentException("时间须有限、非负、严格递增；退化量须有限");
        }
        String unit=s.getUnit()==null?"DAY":s.getUnit().toUpperCase(java.util.Locale.ROOT);
        if(!java.util.Set.of("DAY","HOUR","MINUTE","SECOND","CYCLE").contains(unit))
            throw new IllegalArgumentException("不支持的时间单位："+unit);
        if(s.getEventFlags()!=null && s.getEventFlags().length!=s.getTime().length)
            throw new IllegalArgumentException("事件标记长度须与轨迹一致");
        if(s.getEventFlags()!=null) for(int flag:s.getEventFlags()) if(flag!=0)
            throw new IllegalArgumentException("检测到维修/失效事件，请先按寿命段拆分轨迹");
    }
    public static void request(RulModel.PredictRequest r) {
        if(r==null) throw new IllegalArgumentException("预测请求不能为空");
        series(r.getSeries());
        if(!Double.isFinite(r.getThreshold()) || !(r.getConfidence()>0 && r.getConfidence()<1))
            throw new IllegalArgumentException("阈值须有限，置信水平须在(0,1)内");
    }
}
