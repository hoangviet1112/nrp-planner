export default function AboutPage() {
  return (
    <div className="grid g2" style={{ alignItems: "start" }}>
      <div className="panel stack">
        <h2>Cách dùng</h2>
        <ol style={{ margin: 0, paddingLeft: 20 }}>
          <li><b>Tạo dự án</b>: mới từ đầu, nhập từ hai tệp CSV, hoặc nhân bản dự án minh họa / bộ dữ liệu chuẩn.</li>
          <li><b>Khai báo backlog</b>: mỗi yêu cầu có chi phí và các yêu cầu tiên quyết; mỗi bên liên quan có trọng số và danh sách yêu cầu họ cần.</li>
          <li><b>Chạy tối ưu</b>: chọn thuật toán (khuyến nghị NSGA-II-NRP), theo dõi tiến độ trực tiếp.</li>
          <li><b>Chọn kế hoạch</b>: kéo thanh ngân sách để xem phương án tốt nhất trong ngân sách, hoặc bấm một điểm bất kỳ trên đường biên; ghim một phương án để so sánh; xuất CSV.</li>
          <li><b>So sánh thuật toán</b>: chạy nhiều thuật toán trên cùng dự án rồi đánh dấu “So sánh với” trên trang kết quả.</li>
        </ol>
      </div>
      <div className="panel stack">
        <h2>Mô hình bài toán</h2>
        <p style={{ margin: 0 }}>
          Next Release Problem (Bagnall và cộng sự, 2001; Zhang và cộng sự, 2007): chọn tập yêu cầu cho đợt phát hành tới để
          <b> cực đại tổng trọng số bên liên quan được đáp ứng</b> và <b>cực tiểu tổng chi phí</b>. Một bên liên quan được đáp ứng khi
          mọi yêu cầu họ cần, cùng các yêu cầu tiên quyết bắc cầu, đều được chọn. Hai mục tiêu xung đột nên kết quả là một tập
          phương án đánh đổi (đường biên Pareto); người quản lý chọn điểm phù hợp với ngân sách thực tế.
        </p>
        <h2>Thuật toán</h2>
        <ul style={{ margin: 0, paddingLeft: 20 }}>
          <li><b>NSGA-II-NRP</b> (đề xuất): NSGA-II mã hóa theo khách hàng, kho lưu trữ khởi tạo bằng hai chuỗi tham lam (Greedy và Greedy-S), tìm kiếm cục bộ thêm/bớt khách hàng và lấp khoảng trống theo ngân sách trên kho.</li>
          <li><b>Greedy-S</b>: tham lam theo lợi ích thực tăng thêm (gồm khách hàng được đáp ứng kéo theo) trên chi phí biên.</li>
          <li><b>ILP</b>: quy hoạch nguyên ε-constraint (HiGHS), cho đường biên chính xác — làm chuẩn so sánh, chậm khi dự án lớn.</li>
          <li><b>NSGA-II, SPEA2, MOEA/D, Random, Greedy</b>: các phương pháp đối sánh.</li>
        </ul>
        <p className="muted small" style={{ margin: 0 }}>
          Trên 17 bộ dữ liệu chuẩn (30 lần chạy, 50.000 lần đánh giá), NSGA-II-NRP xếp hạng nhất ở mọi bộ (Friedman p ≈ 10⁻²⁷),
          cách đường biên chính xác dưới 0,5% Hypervolume trong khoảng 15 giây, so với 20–110 phút của ILP.
        </p>
      </div>
    </div>
  );
}
