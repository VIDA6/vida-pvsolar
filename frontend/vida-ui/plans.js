// Capabilities the panel runs for every paid plan. Prices, access length, and
// tool-run quota are not stored here; they come from GET /panel/api/plans/public.
// Wind, exergy, thermodynamics, and optimization stay off this list: they are
// not in the panel tool registry.
export const SHARED_CAPABILITIES = [
  ['Engineering chat', 'گفتگوی مهندسی'],
  ['Preliminary PV system sizing', 'اندازه‌گذاری مقدماتی سامانه خورشیدی'],
  ['Module string and inverter layout', 'آرایش رشته ماژول و اینورتر'],
  ['Battery storage sizing', 'اندازه‌گذاری ذخیرهٔ باتری'],
  ['Energy yield estimate', 'برآورد تولید انرژی'],
  ['Project financial model', 'مدل مالی پروژه'],
  ['Cable voltage-drop calculation', 'محاسبهٔ افت ولتاژ کابل'],
  ['Markdown report of a saved analysis', 'گزارش مارک‌داون تحلیل ذخیره‌شده'],
  ['Saved conversations', 'گفتگوهای ذخیره‌شده'],
  ['Saved project records', 'ثبت پروژه']
];
