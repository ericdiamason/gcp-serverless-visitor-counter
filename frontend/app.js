(function () {
  var count = document.getElementById("count");
  var status = document.getElementById("status");

  fetch("/api", { cache: "no-store" })
    .then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok || data.status !== "success") {
          throw new Error("bad response");
        }
        return data;
      });
    })
    .then(function (data) {
      count.textContent = Number(data.visitor_count).toLocaleString();
    })
    .catch(function () {
      count.textContent = "\u2014";
      status.textContent = "The counter is temporarily unavailable.";
    });
})();
