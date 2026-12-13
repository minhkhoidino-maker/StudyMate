# Chương 4: Cây

## Cây

Cây là một cấu trúc dữ liệu gồm các nút nối với nhau bằng cạnh, không có chu trình. Nút trên cùng gọi là nút gốc. Mỗi nút có thể có nhiều nút con, và nút không có con gọi là nút lá. Độ cao của cây là số cạnh trên đường đi dài nhất từ nút gốc xuống một nút lá. Cây dùng để biểu diễn dữ liệu có thứ bậc: cây thư mục trong máy tính, sơ đồ tổ chức của một công ty, hay mục lục của một quyển sách. Khi học cây, cần nắm ba khái niệm: nút cha, nút con và cây con. Cây con là một nút cùng với tất cả con cháu của nó. Nhờ khái niệm cây con, nhiều thao tác trên cây được viết bằng đệ quy: làm việc với nút gốc, rồi gọi lại chính thao tác đó cho từng cây con. Một cây có n nút thì luôn có đúng n − 1 cạnh, vì mỗi nút trừ nút gốc có đúng một cạnh nối lên nút cha. Tính chất này giúp kiểm tra nhanh một đồ thị có phải là cây hay không.

## Cây nhị phân

Cây nhị phân là cây mà mỗi nút có tối đa hai nút con, gọi là con trái và con phải. Vì chỉ có hai con, mỗi nút thường được cài đặt bằng một bản ghi gồm giá trị, con trỏ trái và con trỏ phải. Một cây nhị phân đầy đủ có mọi nút trong đều có đủ hai con. Một cây nhị phân hoàn chỉnh có mọi tầng đều đầy, trừ tầng cuối được lấp từ trái sang phải. Cây nhị phân hoàn chỉnh có độ cao khoảng log2(n), nên đường đi từ nút gốc tới nút lá rất ngắn. Đây là lý do cây nhị phân hoàn chỉnh được dùng để cài đặt hàng đợi ưu tiên bằng heap. Số nút tối đa ở tầng thứ k của cây nhị phân là 2 mũ k, và một cây nhị phân có độ cao h chứa tối đa 2 mũ (h + 1) trừ 1 nút. Khi vẽ cây nhị phân, con trái luôn đặt bên trái và con phải bên phải, vì thứ tự này có ý nghĩa trong các thuật toán phía sau.

## Cây nhị phân tìm kiếm

Cây nhị phân tìm kiếm là cây nhị phân mà mọi khóa trong cây con trái của một nút đều nhỏ hơn khóa của nút đó, và mọi khóa trong cây con phải đều lớn hơn. Nhờ quy tắc này, tìm một khóa chỉ cần đi một đường từ nút gốc xuống: nếu khóa cần tìm nhỏ hơn thì rẽ trái, lớn hơn thì rẽ phải. Thời gian tìm, thêm và xóa tỉ lệ với độ cao của cây. Nếu cây cân bằng, độ cao khoảng log2(n), nên mỗi thao tác mất O(log n). Nếu thêm các khóa theo thứ tự tăng dần, cây bị lệch thành một đường thẳng và mỗi thao tác mất O(n). Để tránh điều đó, người ta dùng cây tự cân bằng như cây AVL hoặc cây đỏ đen, có thêm bước xoay để giữ độ cao nhỏ. Khi xóa một nút có hai con, ta thay nút đó bằng nút nhỏ nhất của cây con phải, rồi xóa nút nhỏ nhất ấy.

## Duyệt cây nhị phân

Duyệt cây là đi qua mọi nút của cây, mỗi nút đúng một lần. Với cây nhị phân có ba cách duyệt theo chiều sâu. Duyệt trước thăm nút gốc, rồi cây con trái, rồi cây con phải; cách này dùng để sao chép cây. Duyệt giữa thăm cây con trái, rồi nút gốc, rồi cây con phải. Với cây nhị phân tìm kiếm, duyệt giữa cho ra các khóa theo thứ tự tăng dần, nên đây là cách in danh sách đã sắp xếp. Duyệt sau thăm cây con trái, cây con phải, rồi mới tới nút gốc; cách này dùng để xóa cả cây vì con được xóa trước cha. Ngoài ra còn duyệt theo chiều rộng, thăm từng tầng từ trên xuống, cài đặt bằng một hàng đợi. Cả bốn cách đều thăm n nút nên mất O(n) thời gian. Duyệt theo chiều sâu thường viết bằng đệ quy, dựa đúng vào khái niệm cây con đã học ở phần đầu.
