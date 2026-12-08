def gb2cyl(size: int) -> int:
    """This function calculate the number of cylinders.

    A LUN has 54620 cylinders for each 50GB, 10924 for each 10GB of what is
    left and 1093 for each GB after that.
      Samples:
        . 5GB LUN has 5*1093 cylinders
        . 23GB LUN has 2*10924 + 3*1093 cylinders
        . 75GB LUN has 54620 + 2*10924 + 5*1093 cylinders

    :param size: size of lun in GB

    :return: Value of GB in CYL

    """

    fifties, rest = divmod(size, 50)
    tens, units = divmod(rest, 10)

    return fifties * 54620 + tens * 10924 + units * 1093
